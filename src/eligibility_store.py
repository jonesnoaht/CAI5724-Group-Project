"""Private eligibility-statement index.

ClinicalTrials.gov remains the record source. This store holds statement
vectors from Navigator nomic, queried on this machine. A retrieval rank is
not an eligibility determination.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import struct
from datetime import datetime, timezone
from pathlib import Path

from .honesty_bridge import age_cutoff_status
from .navigator_client import EMBED_MODEL, embed_texts, review_criteria
from .patient_schema import PatientProfile

INDEX_PATH = Path(__file__).resolve().parents[1] / ".trial_index" / "eligibility.sqlite"
SCHEMA_VERSION = 2
RECRUITING_CANCER_LABEL = "recruiting-cancer"
RECRUITING_CANCER_SCOPE = {
    "query.cond": "cancer",
    "filter.overallStatus": "RECRUITING",
    "format": "json",
    "countTotal": "true",
}
RECRUITING_CANCER_NOTE = (
    "Recruiting studies whose condition query is cancer "
    "(query.cond=cancer, filter.overallStatus=RECRUITING). "
    "This is not every ClinicalTrials.gov study."
)
SPLITTER_VERSION = "2"
_ABBREVIATION = re.compile(r"\b(?:e\.g|i\.e|u\.s|vs|dr|mr|mrs|no|fig|al|etc)\.", re.IGNORECASE)
_DIAGNOSIS_STOP = {
    "cancer",
    "carcinoma",
    "tumor",
    "tumour",
    "stage",
    "with",
    "from",
    "type",
    "cell",
    "adenocarcinoma",
    "advanced",
    "metastatic",
}


def split_statements(text: str) -> list[str]:
    """Split an eligibility block into reviewable statements.

    A period inside an abbreviation such as e.g. is not a statement boundary.
    The tail is kept. A 40-statement cap dropped later exclusions.
    """
    raw = (text or "").replace("\r", "\n")
    protected = _ABBREVIATION.sub(lambda match: match.group(0).replace(".", "\u0001"), raw)
    protected = re.sub(r"(\d)\.(\d)", lambda match: match.group(1) + "\u0001" + match.group(2), protected)
    pieces: list[str] = []
    for line in protected.split("\n"):
        line = line.strip(" \t-*•")
        if not line:
            continue
        for piece in line.replace(";", ".").split("."):
            statement = " ".join(piece.replace("\u0001", ".").split())
            if len(statement) < 12:
                continue
            lowered = statement.lower().rstrip(":")
            if lowered in {"inclusion criteria", "exclusion criteria", "key inclusion criteria"}:
                continue
            pieces.append(statement)
    return pieces


def _has_nsclc(text: str) -> bool:
    return re.search(r"non-small cell|non small cell|\bnsclc\b", text) is not None


def _has_sclc(text: str) -> bool:
    stripped = re.sub(r"non-small cell|non small cell|\bnsclc\b", " ", text)
    return re.search(r"small cell|\bsclc\b", stripped) is not None


def _has_lung_adenocarcinoma(text: str) -> bool:
    return re.search(r"lung adenocarcinoma|adenocarcinoma of the lung", text) is not None


def lists_saved_diagnosis(profile: PatientProfile, trial) -> bool:
    """True when the condition or title lists the saved diagnosis.

    A pan-tumor label such as Solid Tumors does not count. Eligibility prose
    is not used, because an exclusion can name another cancer. Non-small cell
    is not a match for small cell, and the reverse is not a match either.
    Lung adenocarcinoma counts for a non-small cell adenocarcinoma profile.
    """
    text = f"{getattr(trial, 'condition', '') or ''} {getattr(trial, 'title', '') or ''}".lower()
    diagnosis = (profile.diagnosis or "").lower()
    if _has_nsclc(diagnosis) or (
        "lung" in diagnosis and "adenocarcinoma" in diagnosis and not _has_sclc(diagnosis)
    ):
        return _has_nsclc(text) or _has_lung_adenocarcinoma(text)
    if _has_sclc(diagnosis):
        return _has_sclc(text) and not _has_nsclc(text)
    words = [
        word
        for word in re.findall(r"[a-z][a-z0-9-]{3,}", diagnosis)
        if word not in _DIAGNOSIS_STOP
    ]
    if words:
        return any(word in text for word in words)
    cancer = (profile.cancer_type or "").strip().lower()
    if not cancer or cancer == "other":
        return True
    return cancer in text


def profile_query_text(profile: PatientProfile) -> str:
    biomarkers = " ".join(profile.biomarkers or [])
    therapies = " ".join(profile.prior_therapies or [])
    return " ".join(
        part
        for part in (
            profile.diagnosis or "",
            profile.cancer_type or "",
            f"stage {profile.stage}" if profile.stage else "",
            biomarkers,
            f"ECOG {profile.performance_status}" if profile.performance_status else "",
            f"prior {therapies}" if therapies else "",
            f"age {profile.age}" if profile.age is not None else "",
            profile.sex or "",
        )
        if part
    )


def index_trials(trials, index_path: Path | None = None) -> int:
    """Embed eligibility statements and store them. Returns the statement count."""
    rows = []
    for trial in trials:
        for statement in split_statements(trial.eligibility_criteria or ""):
            rows.append((trial, statement))
    if not rows:
        return 0
    vectors = []
    batch = 8
    for start in range(0, len(rows), batch):
        chunk = rows[start : start + batch]
        vectors.extend(embed_texts([statement for _trial, statement in chunk]))
    if len(vectors) != len(rows):
        raise RuntimeError("Embedding count did not match eligibility statements.")
    width = len(vectors[0])
    path = Path(index_path) if index_path is not None else INDEX_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS statements (
                id TEXT PRIMARY KEY,
                nct_id TEXT NOT NULL,
                title TEXT,
                condition TEXT,
                url TEXT,
                statement TEXT NOT NULL,
                embedding BLOB NOT NULL,
                dim INTEGER NOT NULL,
                model TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS trial_split_version (
                nct_id TEXT PRIMARY KEY,
                splitter_version TEXT NOT NULL
            )
            """
        )
        for nct_id in {trial.nct_id for trial, _statement in rows}:
            conn.execute("DELETE FROM statements WHERE nct_id=?", (nct_id,))
        for (trial, statement), vector in zip(rows, vectors):
            if len(vector) != width:
                raise RuntimeError("Navigator embedding length changed.")
            digest = hashlib.sha256(f"{trial.nct_id}\n{statement}".encode()).hexdigest()
            conn.execute(
                """
                INSERT INTO statements
                    (id, nct_id, title, condition, url, statement, embedding, dim, model)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    condition=excluded.condition,
                    url=excluded.url,
                    embedding=excluded.embedding,
                    dim=excluded.dim,
                    model=excluded.model
                """,
                (
                    digest,
                    trial.nct_id,
                    trial.title,
                    trial.condition,
                    trial.url,
                    statement,
                    _pack(vector),
                    width,
                    EMBED_MODEL,
                ),
            )
            conn.execute(
                """
                INSERT INTO trial_split_version (nct_id, splitter_version)
                VALUES (?, ?)
                ON CONFLICT(nct_id) DO UPDATE SET splitter_version=excluded.splitter_version
                """,
                (trial.nct_id, SPLITTER_VERSION),
            )
    return len(rows)


def save_corpus_trials(trials, expected_total: int | None = None) -> None:
    """Keep the downloaded trial records so matching can use sites after the page is gone."""
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(INDEX_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS corpus_trials (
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
            """
            CREATE TABLE IF NOT EXISTS corpus_meta (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        if expected_total is not None:
            conn.execute(
                "INSERT INTO corpus_meta (key, value) VALUES ('expected_total', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(expected_total),),
            )
        for trial in trials:
            conn.execute(
                """
                INSERT INTO corpus_trials
                    (nct_id, title, condition, eligibility, brief_summary, phase, sponsor, url, locations_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(nct_id) DO UPDATE SET
                    title=excluded.title,
                    condition=excluded.condition,
                    eligibility=excluded.eligibility,
                    brief_summary=excluded.brief_summary,
                    phase=excluded.phase,
                    sponsor=excluded.sponsor,
                    url=excluded.url,
                    locations_json=excluded.locations_json
                """,
                (
                    trial.nct_id,
                    trial.title,
                    trial.condition,
                    trial.eligibility_criteria,
                    trial.brief_summary,
                    trial.phase,
                    trial.sponsor,
                    trial.url,
                    json.dumps(trial.locations or []),
                ),
            )


def nct_ids_with_statements(nct_ids: set[str]) -> set[str]:
    """NCT ids that have at least one stored eligibility statement."""
    if not nct_ids or not INDEX_PATH.is_file():
        return set()
    found = set()
    ids = list(nct_ids)
    with sqlite3.connect(INDEX_PATH) as conn:
        for start in range(0, len(ids), 400):
            chunk = ids[start : start + 400]
            marks = ",".join("?" for _ in chunk)
            try:
                rows = conn.execute(
                    f"SELECT DISTINCT nct_id FROM statements WHERE nct_id IN ({marks})",
                    chunk,
                ).fetchall()
            except sqlite3.OperationalError:
                return set()
            found.update(row[0] for row in rows)
    return found


def indexed_nct_ids() -> set[str]:
    if not INDEX_PATH.is_file():
        return set()
    with sqlite3.connect(INDEX_PATH) as conn:
        try:
            rows = conn.execute(
                "SELECT nct_id FROM trial_split_version WHERE splitter_version=?",
                (SPLITTER_VERSION,),
            ).fetchall()
        except sqlite3.OperationalError:
            return set()
    return {row[0] for row in rows}


def corpus_status(index_path: Path | None = None) -> dict:
    path = Path(index_path) if index_path is not None else INDEX_PATH
    if not path.is_file():
        return {"trials": 0, "statements": 0, "embedded_trials": 0, "expected_total": None}
    with sqlite3.connect(path) as conn:
        trials = _count(conn, "corpus_trials")
        statements = _count(conn, "statements")
        try:
            embedded = conn.execute("SELECT COUNT(DISTINCT nct_id) FROM statements").fetchone()
            embedded_trials = int(embedded[0] if embedded else 0)
        except sqlite3.OperationalError:
            embedded_trials = 0
        expected = None
        try:
            row = conn.execute(
                "SELECT value FROM corpus_meta WHERE key='expected_total'"
            ).fetchone()
            expected = int(row[0]) if row else None
        except sqlite3.OperationalError:
            expected = None
    return {
        "trials": trials,
        "statements": statements,
        "embedded_trials": embedded_trials,
        "expected_total": expected,
    }


def load_corpus_trial(nct_id: str, index_path: Path | None = None):
    from .clinicaltrials_client import TrialRecord

    path = Path(index_path) if index_path is not None else INDEX_PATH
    if not path.is_file():
        return None
    with sqlite3.connect(path) as conn:
        try:
            row = conn.execute(
                "SELECT title, condition, eligibility, brief_summary, phase, sponsor, url, locations_json "
                "FROM corpus_trials WHERE nct_id=?",
                (nct_id,),
            ).fetchone()
        except sqlite3.OperationalError:
            return None
    if row is None:
        return None
    return TrialRecord(
        nct_id=nct_id,
        title=row[0] or "",
        condition=row[1] or "",
        brief_summary=row[3] or "",
        eligibility_criteria=row[2] or "",
        phase=row[4],
        sponsor=row[5],
        url=row[6],
        locations=json.loads(row[7] or "[]"),
    )


def scope_stored_trials(profile: PatientProfile, radius_miles: int, patient_coords) -> dict:
    """Diagnosis and an open U.S. site inside the radius come before similarity."""
    from .geo import nearest_site

    empty = {
        "loaded": 0,
        "same_type": [],
        "within": [],
        "farther": [],
        "not_enrolling": [],
        "closest": None,
        "diagnosis_excluded": 0,
    }
    if not INDEX_PATH.is_file():
        return empty
    with sqlite3.connect(INDEX_PATH) as conn:
        try:
            rows = conn.execute(
                "SELECT nct_id, title, condition, eligibility, brief_summary, phase, sponsor, url, locations_json "
                "FROM corpus_trials"
            ).fetchall()
        except sqlite3.OperationalError:
            return empty
    trials = []
    for row in rows:
        trial = load_corpus_trial(row[0])
        if trial is not None:
            trials.append(trial)
    same_type = [trial for trial in trials if lists_saved_diagnosis(profile, trial)]
    within = []
    farther = []
    not_enrolling = []
    closest = None
    for trial in same_type:
        if patient_coords is None:
            within.append((trial, None))
            continue
        miles, _site, _coords = nearest_site(trial.locations or [], *patient_coords)
        if miles is None:
            not_enrolling.append(trial)
        elif miles > int(radius_miles):
            farther.append((trial, miles))
            if closest is None or miles < closest[0]:
                closest = (miles, trial.nct_id)
        else:
            within.append((trial, miles))
            if closest is None or miles < closest[0]:
                closest = (miles, trial.nct_id)
    return {
        "loaded": len(trials),
        "same_type": same_type,
        "within": within,
        "farther": farther,
        "not_enrolling": not_enrolling,
        "closest": closest,
        "diagnosis_excluded": len(trials) - len(same_type),
    }


def _load_statement_rows(conn: sqlite3.Connection, allowed_nct_ids: set[str] | None):
    columns = "nct_id, title, condition, url, statement, embedding, dim, model"
    if allowed_nct_ids is None:
        return conn.execute(f"SELECT {columns} FROM statements").fetchall()
    rows = []
    ids = list(allowed_nct_ids)
    for start in range(0, len(ids), 400):
        chunk = ids[start : start + 400]
        marks = ",".join("?" for _ in chunk)
        rows.extend(
            conn.execute(
                f"SELECT {columns} FROM statements WHERE nct_id IN ({marks})",
                chunk,
            ).fetchall()
        )
    return rows


def retrieve_for_profile(
    profile: PatientProfile,
    limit: int = 24,
    allowed_nct_ids: set[str] | None = None,
) -> list[RankedTrial]:
    """Rank statements only inside an already chosen candidate set.

    Similarity does not remove a trial from that set, and it does not add a
    trial from outside it. An empty candidate set returns no matches.
    """
    from .ranking import RankedTrial

    if allowed_nct_ids is not None and not allowed_nct_ids:
        return []
    if not INDEX_PATH.is_file():
        return []
    query = profile_query_text(profile)
    if not query.strip():
        return []
    query_vector = embed_texts([query])[0]
    with sqlite3.connect(INDEX_PATH) as conn:
        stored = _load_statement_rows(conn, allowed_nct_ids)
    if not stored:
        return []
    if any(row[7] != EMBED_MODEL or row[6] != len(query_vector) for row in stored):
        raise RuntimeError("Stored embedding model or length does not match this Navigator query.")
    scored = []
    for nct_id, title, condition, url, statement, blob, _dim, _model in stored:
        vector = _unpack(blob)
        scored.append((_cosine(query_vector, vector), nct_id, title, condition, url, statement))
    scored.sort(key=lambda item: item[0], reverse=True)
    by_trial: dict[str, dict] = {}
    for score, nct_id, title, condition, url, statement in scored:
        bucket = by_trial.setdefault(
            nct_id,
            {"score": score, "title": title, "condition": condition, "url": url, "statements": []},
        )
        bucket["score"] = max(bucket["score"], score)
        age_line = "age" in statement.lower()
        if statement in bucket["statements"]:
            continue
        if len(bucket["statements"]) < 6 or age_line:
            bucket["statements"].append(statement)
    ordered = rank_ids_within_scope(
        [nct_id for _score, nct_id, *_rest in scored],
        set(by_trial),
        limit=5,
    )
    ranked = []
    for nct_id in ordered:
        bucket = by_trial[nct_id]
        flags = _label_statements(profile, bucket["statements"])
        from .clinicaltrials_client import TrialRecord

        trial = TrialRecord(
            nct_id=nct_id,
            title=bucket["title"] or "",
            condition=bucket["condition"] or "",
            brief_summary="",
            eligibility_criteria="\n".join(bucket["statements"]),
            url=bucket["url"],
        )
        failed = sum(1 for flag in flags if flag.status == "not_met")
        uncertain = sum(1 for flag in flags if flag.status == "uncertain")
        ranked.append(
            RankedTrial(
                trial=trial,
                score=bucket["score"],
                confidence=0.0 if failed else max(0.1, 1.0 - 0.1 * uncertain),
                criteria=flags,
                reason_summary=(
                    "Ordered by eligibility-statement similarity inside the diagnosis and radius set. "
                    "This rank is not an eligibility determination."
                    + (f" Failed criteria shown: {failed}." if failed else "")
                ),
            )
        )
    return ranked


def apply_numeric_override(profile: PatientProfile, statement: str, status: str, evidence: str) -> tuple[str, str, bool]:
    """A failed or unparsed age cutoff can block met. It cannot create met.

    A reviewer's not_met is kept. A passing age on a compound sentence does not
    replace that label, and it does not mark the sentence met by itself.
    """
    numeric = age_cutoff_status(profile.age, statement)
    if numeric is None or status == "not_met":
        return status, evidence, False
    numeric_status, numeric_evidence = numeric
    if numeric_status == "not_met":
        return "not_met", numeric_evidence, True
    if numeric_status == "uncertain" and status == "met":
        return "uncertain", numeric_evidence, True
    return status, evidence, False


def rank_ids_within_scope(similarity_order: list[str], in_scope_ids: set[str], limit: int = 5) -> list[str]:
    """Keep similarity order, but only among ids already inside the candidate set."""
    kept = []
    for nct_id in similarity_order:
        if nct_id in in_scope_ids and nct_id not in kept:
            kept.append(nct_id)
        if len(kept) >= limit:
            break
    return kept


def _label_statements(profile: PatientProfile, statements: list[str]) -> list[CriterionFlag]:
    reviews = review_criteria(profile_query_text(profile), statements)
    from .ranking import CriterionFlag, RankedTrial

    flags = []
    for statement, review in zip(statements, reviews):
        status, evidence, is_numeric = apply_numeric_override(
            profile,
            statement,
            review["status"],
            review["evidence"],
        )
        flags.append(CriterionFlag(statement, status, evidence, is_numeric=is_numeric))
    return flags


def _count(conn: sqlite3.Connection, table: str) -> int:
    try:
        row = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()
    except sqlite3.OperationalError:
        return 0
    return int(row[0] if row else 0)


def _pack(vector: list[float]) -> bytes:
    return struct.pack(f"<{len(vector)}f", *vector)


def _unpack(blob: bytes) -> list[float]:
    count = len(blob) // 4
    return list(struct.unpack(f"<{count}f", blob))


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _index_path(index_path: Path | None = None) -> Path:
    return Path(index_path) if index_path is not None else INDEX_PATH


def _scope_identity(params: dict | None = None) -> str:
    source = params or RECRUITING_CANCER_SCOPE
    stable = {
        "filter.overallStatus": source["filter.overallStatus"],
        "query.cond": source["query.cond"],
    }
    blob = json.dumps(stable, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def _migrate_v1_baseline(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS statements (
            id TEXT PRIMARY KEY,
            nct_id TEXT NOT NULL,
            title TEXT,
            condition TEXT,
            url TEXT,
            statement TEXT NOT NULL,
            embedding BLOB NOT NULL,
            dim INTEGER NOT NULL,
            model TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS trial_split_version (
            nct_id TEXT PRIMARY KEY,
            splitter_version TEXT NOT NULL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS corpus_trials (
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
        """
        CREATE TABLE IF NOT EXISTS corpus_meta (
            key TEXT PRIMARY KEY,
            value TEXT
        )
        """
    )


def _migrate_v2_harvest_runs(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS harvest_runs (
            id INTEGER PRIMARY KEY,
            query_identity TEXT NOT NULL,
            scope_label TEXT NOT NULL,
            scope_params_json TEXT NOT NULL,
            scope_note TEXT NOT NULL,
            upstream_total INTEGER,
            upstream_total_observed_at TEXT,
            next_page_token TEXT,
            state TEXT NOT NULL,
            error TEXT,
            started_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            completed_at TEXT,
            pages_committed INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_harvest_runs_identity
        ON harvest_runs (query_identity, id)
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS harvest_restarts (
            id INTEGER PRIMARY KEY,
            run_id INTEGER NOT NULL,
            reason TEXT NOT NULL,
            expired_token TEXT,
            restarted_at TEXT NOT NULL,
            FOREIGN KEY (run_id) REFERENCES harvest_runs(id)
        )
        """
    )


_MIGRATIONS = (
    (1, _migrate_v1_baseline),
    (2, _migrate_v2_harvest_runs),
)


def ensure_schema(conn: sqlite3.Connection) -> int:
    """Apply versioned migrations. Existing rows are left in place."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
    now = _utc_now()
    for version, migrate in _MIGRATIONS:
        if version in applied:
            continue
        migrate(conn)
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (version, now),
        )
    return _MIGRATIONS[-1][0]


def _connect(index_path: Path | None = None) -> sqlite3.Connection:
    path = _index_path(index_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    ensure_schema(conn)
    return conn


def _upsert_corpus_trials(conn: sqlite3.Connection, trials) -> None:
    for trial in trials:
        conn.execute(
            """
            INSERT INTO corpus_trials
                (nct_id, title, condition, eligibility, brief_summary, phase, sponsor, url, locations_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(nct_id) DO UPDATE SET
                title=excluded.title,
                condition=excluded.condition,
                eligibility=excluded.eligibility,
                brief_summary=excluded.brief_summary,
                phase=excluded.phase,
                sponsor=excluded.sponsor,
                url=excluded.url,
                locations_json=excluded.locations_json
            """,
            (
                trial.nct_id,
                trial.title,
                trial.condition,
                trial.eligibility_criteria,
                trial.brief_summary,
                trial.phase,
                trial.sponsor,
                trial.url,
                json.dumps(trial.locations or []),
            ),
        )


def _trial_from_stored(nct_id: str, row) -> object:
    from .clinicaltrials_client import TrialRecord

    return TrialRecord(
        nct_id=nct_id,
        title=row[0] or "",
        condition=row[1] or "",
        brief_summary=row[3] or "",
        eligibility_criteria=row[2] or "",
        phase=row[4],
        sponsor=row[5],
        url=row[6],
        locations=json.loads(row[7] or "[]"),
    )


def _run_from_row(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "query_identity": row["query_identity"],
        "scope_label": row["scope_label"],
        "scope_params": json.loads(row["scope_params_json"]),
        "scope_note": row["scope_note"],
        "upstream_total": row["upstream_total"],
        "upstream_total_observed_at": row["upstream_total_observed_at"],
        "next_page_token": row["next_page_token"],
        "state": row["state"],
        "error": row["error"],
        "started_at": row["started_at"],
        "updated_at": row["updated_at"],
        "completed_at": row["completed_at"],
        "pages_committed": row["pages_committed"],
    }


def _latest_run_row(conn: sqlite3.Connection, identity: str):
    return conn.execute(
        """
        SELECT * FROM harvest_runs
        WHERE query_identity=?
        ORDER BY id DESC
        LIMIT 1
        """,
        (identity,),
    ).fetchone()


def _empty_status() -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "scope_label": RECRUITING_CANCER_LABEL,
        "scope_params": dict(RECRUITING_CANCER_SCOPE),
        "scope_note": RECRUITING_CANCER_NOTE,
        "query_identity": _scope_identity(),
        "run_id": None,
        "state": None,
        "complete": False,
        "next_page_token": None,
        "upstream_total": None,
        "upstream_total_observed_at": None,
        "error": None,
        "started_at": None,
        "updated_at": None,
        "completed_at": None,
        "pages_committed": 0,
        "restarts": [],
        "trials": 0,
        "statements": 0,
        "embedded_trials": 0,
        "expected_total": None,
    }


def harvest_status(index_path: Path | None = None) -> dict:
    """Read harvest state. Does not download or embed."""
    path = _index_path(index_path)
    status = _empty_status()
    if not path.is_file():
        return status
    conn = _connect(path)
    try:
        status["schema_version"] = int(
            conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()[0]
        )
        counts = corpus_status(path)
        status.update(
            {
                "trials": counts["trials"],
                "statements": counts["statements"],
                "embedded_trials": counts["embedded_trials"],
                "expected_total": counts["expected_total"],
            }
        )
        row = _latest_run_row(conn, _scope_identity())
        if row is None:
            return status
        run = _run_from_row(row)
        restarts = [
            {
                "id": item["id"],
                "run_id": item["run_id"],
                "reason": item["reason"],
                "expired_token": item["expired_token"],
                "restarted_at": item["restarted_at"],
            }
            for item in conn.execute(
                """
                SELECT id, run_id, reason, expired_token, restarted_at
                FROM harvest_restarts
                WHERE run_id=?
                ORDER BY id
                """,
                (run["id"],),
            )
        ]
        status.update(
            {
                "run_id": run["id"],
                "query_identity": run["query_identity"],
                "scope_label": run["scope_label"],
                "scope_params": run["scope_params"],
                "scope_note": run["scope_note"],
                "state": run["state"],
                "complete": run["state"] == "complete",
                "next_page_token": run["next_page_token"],
                "upstream_total": run["upstream_total"],
                "upstream_total_observed_at": run["upstream_total_observed_at"],
                "error": run["error"],
                "started_at": run["started_at"],
                "updated_at": run["updated_at"],
                "completed_at": run["completed_at"],
                "pages_committed": run["pages_committed"],
                "restarts": restarts,
            }
        )
        return status
    finally:
        conn.close()


def open_harvest_run(index_path: Path | None = None) -> dict:
    """Open the saved recruiting-cancer run, or start one. Does not download."""
    conn = _connect(index_path)
    try:
        identity = _scope_identity()
        row = _latest_run_row(conn, identity)
        if row is not None:
            return _run_from_row(row)
        now = _utc_now()
        params = dict(RECRUITING_CANCER_SCOPE)
        cur = conn.execute(
            """
            INSERT INTO harvest_runs (
                query_identity, scope_label, scope_params_json, scope_note,
                state, started_at, updated_at, pages_committed
            ) VALUES (?, ?, ?, ?, 'running', ?, ?, 0)
            """,
            (
                identity,
                RECRUITING_CANCER_LABEL,
                json.dumps(params, sort_keys=True),
                RECRUITING_CANCER_NOTE,
                now,
                now,
            ),
        )
        conn.execute(
            "INSERT INTO corpus_meta (key, value) VALUES ('scope_label', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (RECRUITING_CANCER_LABEL,),
        )
        conn.execute(
            "INSERT INTO corpus_meta (key, value) VALUES ('scope_note', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (RECRUITING_CANCER_NOTE,),
        )
        conn.execute(
            "INSERT INTO corpus_meta (key, value) VALUES ('scope_params', ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (json.dumps(params, sort_keys=True),),
        )
        run_id = cur.lastrowid
        stored = conn.execute("SELECT * FROM harvest_runs WHERE id=?", (run_id,)).fetchone()
        return _run_from_row(stored)
    finally:
        conn.close()


def commit_harvest_page(
    index_path,
    run_id: int,
    trials,
    *,
    next_page_token: str | None,
    upstream_total: int | None,
    observed_at: str,
    before_commit=None,
) -> None:
    """Upsert one page and the next-token checkpoint in one transaction.

    Completion is the absence of a next page token. A stored count that matches
    the upstream total is not a completion marker.
    """
    conn = _connect(index_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        _upsert_corpus_trials(conn, trials)
        finished = not next_page_token
        if finished:
            conn.execute(
                """
                UPDATE harvest_runs
                SET next_page_token=NULL,
                    state='complete',
                    error=NULL,
                    upstream_total=COALESCE(?, upstream_total),
                    upstream_total_observed_at=CASE WHEN ? IS NULL THEN upstream_total_observed_at ELSE ? END,
                    updated_at=?,
                    completed_at=?,
                    pages_committed=pages_committed+1
                WHERE id=?
                """,
                (upstream_total, upstream_total, observed_at, observed_at, observed_at, run_id),
            )
        else:
            conn.execute(
                """
                UPDATE harvest_runs
                SET next_page_token=?,
                    state='running',
                    error=NULL,
                    upstream_total=COALESCE(?, upstream_total),
                    upstream_total_observed_at=CASE WHEN ? IS NULL THEN upstream_total_observed_at ELSE ? END,
                    updated_at=?,
                    completed_at=NULL,
                    pages_committed=pages_committed+1
                WHERE id=?
                """,
                (next_page_token, upstream_total, upstream_total, observed_at, observed_at, run_id),
            )
        if upstream_total is not None:
            conn.execute(
                "INSERT INTO corpus_meta (key, value) VALUES ('expected_total', ?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (str(upstream_total),),
            )
        if before_commit is not None:
            before_commit()
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def record_cursor_restart(index_path, run_id: int, *, expired_token: str | None, reason: str, observed_at: str | None = None) -> None:
    """Record an expired cursor and return the same query to its first page."""
    now = observed_at or _utc_now()
    conn = _connect(index_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            INSERT INTO harvest_restarts (run_id, reason, expired_token, restarted_at)
            VALUES (?, ?, ?, ?)
            """,
            (run_id, reason, expired_token, now),
        )
        conn.execute(
            """
            UPDATE harvest_runs
            SET next_page_token=NULL,
                state='running',
                error=NULL,
                completed_at=NULL,
                updated_at=?
            WHERE id=?
            """,
            (now, run_id),
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _mark_harvest_error(index_path, run_id: int, message: str) -> None:
    now = _utc_now()
    conn = _connect(index_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE harvest_runs SET state='error', error=?, updated_at=? WHERE id=?",
            (message, now, run_id),
        )
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


def _page_parts(page):
    if isinstance(page, dict):
        return page.get("records") or [], page.get("next_page_token"), page.get("total_count")
    return page.records, getattr(page, "next_page_token", None), getattr(page, "total_count", None)


def run_harvest(fetch_page, *, index_path: Path | None = None, max_pages: int = 1, resume: bool = True) -> dict:
    """Commit at most max_pages pages. Resume continues from the checkpoint.

    An expired cursor restarts the same query. A page limit does not mark the
    run complete. This function does not embed.
    """
    if max_pages < 1:
        raise ValueError("max_pages must be at least 1")
    path = _index_path(index_path)
    current = harvest_status(path) if path.is_file() else _empty_status()
    if current["state"] in {"running", "error"} and not resume:
        raise RuntimeError(
            "A harvest run is already open. Pass resume=True to continue from the checkpoint."
        )
    if current["state"] == "complete":
        return current
    run = open_harvest_run(path)
    token = run["next_page_token"]
    committed = 0
    restarts = 0
    while committed < max_pages:
        try:
            page = fetch_page(token)
        except Exception as exc:
            if getattr(exc, "expired_page_token", False) and token and restarts < 1:
                record_cursor_restart(
                    path,
                    run["id"],
                    expired_token=getattr(exc, "token", None) or token,
                    reason=str(exc),
                )
                token = None
                restarts += 1
                continue
            _mark_harvest_error(path, run["id"], str(exc))
            raise
        records, next_token, total = _page_parts(page)
        if next_token == "":
            next_token = None
        commit_harvest_page(
            path,
            run["id"],
            records,
            next_page_token=next_token,
            upstream_total=total,
            observed_at=_utc_now(),
        )
        committed += 1
        token = next_token
        if not next_token:
            break
    return harvest_status(path)


_LIST_FILTERS = {"condition", "title", "phase", "sponsor", "nct_id", "embedded"}


def list_studies(offset: int = 0, limit: int = 50, filters: dict | None = None, index_path: Path | None = None) -> list:
    """Return stored studies, including ones with no embeddings.

    Pagination is by nct_id. It is not the five-id ranking cap.
    """
    if offset < 0 or limit < 0:
        raise ValueError("offset and limit must be non-negative")
    selected = filters or {}
    unknown = set(selected) - _LIST_FILTERS
    if unknown:
        raise ValueError(f"Unknown filter: {', '.join(sorted(unknown))}")
    path = _index_path(index_path)
    if not path.is_file():
        return []
    clauses = []
    params: list = []
    for key in ("condition", "title", "phase", "sponsor"):
        if selected.get(key):
            clauses.append(f"lower(COALESCE({key}, '')) LIKE ?")
            params.append(f"%{str(selected[key]).lower()}%")
    if selected.get("nct_id"):
        clauses.append("nct_id=?")
        params.append(selected["nct_id"])
    if "embedded" in selected:
        exists = (
            "EXISTS (SELECT 1 FROM statements s WHERE s.nct_id = corpus_trials.nct_id)"
        )
        clauses.append(exists if selected["embedded"] else f"NOT {exists}")
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    conn = _connect(path)
    try:
        rows = conn.execute(
            f"""
            SELECT nct_id, title, condition, eligibility, brief_summary, phase, sponsor, url, locations_json
            FROM corpus_trials
            {where}
            ORDER BY nct_id
            LIMIT ? OFFSET ?
            """,
            (*params, limit, offset),
        ).fetchall()
    finally:
        conn.close()
    return [_trial_from_stored(row[0], row[1:]) for row in rows]


def get_study(nct_id: str, index_path: Path | None = None):
    """Return one stored study whether or not it has embeddings."""
    return load_corpus_trial(nct_id, index_path)


def studies_missing_embeddings(index_path: Path | None = None) -> list[str]:
    """Stored NCT ids that do not yet have the current splitter version."""
    path = _index_path(index_path)
    if not path.is_file():
        return []
    conn = _connect(path)
    try:
        rows = conn.execute(
            """
            SELECT c.nct_id
            FROM corpus_trials c
            WHERE NOT EXISTS (
                SELECT 1 FROM trial_split_version v
                WHERE v.nct_id = c.nct_id AND v.splitter_version = ?
            )
            ORDER BY
                CASE
                    WHEN lower(COALESCE(c.condition, '')) LIKE '%non-small cell%'
                      OR lower(COALESCE(c.condition, '')) LIKE '%nsclc%'
                      OR lower(COALESCE(c.title, '')) LIKE '%non-small cell%'
                      OR lower(COALESCE(c.title, '')) LIKE '%nsclc%'
                      OR lower(COALESCE(c.condition, '')) LIKE '%lung adenocarcinoma%'
                      OR lower(COALESCE(c.title, '')) LIKE '%lung adenocarcinoma%'
                    THEN 0 ELSE 1
                END,
                c.nct_id
            """,
            (SPLITTER_VERSION,),
        ).fetchall()
    finally:
        conn.close()
    return [row[0] for row in rows]

