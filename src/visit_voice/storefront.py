"""Read the saved eligibility store. Do not download a corpus from the page.

Expected names on ``src.eligibility_store`` are ``list_studies`` and ``get_study``.
When those names are absent, this calls ``indexed_nct_ids`` and ``load_corpus_trial``.
"""

from __future__ import annotations


def _default_store():
    from src import eligibility_store

    return eligibility_store


def _summary(trial, nct_id: str) -> dict:
    if trial is None:
        return {"nct_id": nct_id, "title": "", "condition": ""}
    if isinstance(trial, dict):
        return {
            "nct_id": trial.get("nct_id") or nct_id,
            "title": trial.get("title") or "",
            "condition": trial.get("condition") or "",
        }
    return {
        "nct_id": getattr(trial, "nct_id", None) or nct_id,
        "title": getattr(trial, "title", "") or "",
        "condition": getattr(trial, "condition", "") or "",
    }


def _total(store, fallback: int) -> int:
    indexed = getattr(store, "indexed_nct_ids", None)
    if callable(indexed):
        try:
            return len(indexed())
        except Exception:
            pass
    return fallback


def _study_id(study) -> str:
    if isinstance(study, dict):
        return str(study.get("nct_id") or "")
    return str(getattr(study, "nct_id", "") or "")


def list_studies(*, limit: int, offset: int, store=None) -> dict:
    store = store or _default_store()
    if hasattr(store, "list_studies"):
        result = store.list_studies(limit=limit, offset=offset)
        if isinstance(result, dict):
            return result
        # Real eligibility_store.list_studies returns the page as a list of
        # trials; normalize it into the {studies, total, limit, offset} page
        # dict the caller reads with .get("total") / .get("studies").
        studies = [_summary(study, _study_id(study)) for study in (result or [])]
        return {
            "studies": studies,
            "total": _total(store, len(studies)),
            "limit": limit,
            "offset": offset,
        }
    ids = sorted(store.indexed_nct_ids())
    page = ids[offset : offset + limit]
    studies = [_summary(store.load_corpus_trial(nct_id), nct_id) for nct_id in page]
    return {"studies": studies, "total": len(ids), "limit": limit, "offset": offset}


def get_study(nct_id: str, store=None):
    store = store or _default_store()
    if hasattr(store, "get_study"):
        return store.get_study(nct_id)
    return store.load_corpus_trial(nct_id)
