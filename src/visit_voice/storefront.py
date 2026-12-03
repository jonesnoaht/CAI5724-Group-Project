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


def list_studies(*, limit: int, offset: int, store=None) -> dict:
    store = store or _default_store()
    if hasattr(store, "list_studies"):
        return store.list_studies(limit=limit, offset=offset)
    ids = sorted(store.indexed_nct_ids())
    page = ids[offset : offset + limit]
    studies = [_summary(store.load_corpus_trial(nct_id), nct_id) for nct_id in page]
    return {"studies": studies, "total": len(ids), "limit": limit, "offset": offset}


def get_study(nct_id: str, store=None):
    store = store or _default_store()
    if hasattr(store, "get_study"):
        return store.get_study(nct_id)
    return store.load_corpus_trial(nct_id)
