"""Concept 18: similarity-order recall versus stable NCT-ID order.

Compare recall at a fixed review depth (default 5) between a supplied
similarity order and the stable ascending NCT-ID order of the identical
scoped studies. The reported metric is similarity recall minus reference
recall, with both numerators and the common denominator.

Incomplete scoped candidates and missing authored relevance references are
gaps. Missing studies are not invented to complete either order or the
relevance set. This module does not scan the filesystem, call a model, or
write files at import or at evaluation time.
"""

from __future__ import annotations

CONCEPT_ID = "c18"
DEFAULT_REVIEW_DEPTH = 5
METRIC_NAME = "similarity_minus_reference_recall_at_depth"

_GAP_INCOMPLETE = "incomplete_scoped_candidates"
_GAP_RELEVANCE = "missing_authored_relevance_references"
_GAP_INVALID = "invalid_inputs"


def evaluate(inputs):
    """Return the concept-18 check result for a supplied fixture.

    ``inputs`` is a mapping with:

    - ``scoped_studies``: records (or NCT-ID strings) for the candidate set.
      A record is incomplete when ``nct_id`` is missing or blank, or when
      ``complete`` is false or ``incomplete`` is true.
    - ``similarity_order``: the supplied order of those same studies. List
      order is the order. Scores, if present, are ignored.
    - ``relevance_references``: authored relevance judgments, one per scoped
      study. Each needs ``nct_id`` and boolean ``relevant``. ``authored``
      defaults to true only because the record was supplied in this list;
      an explicit false does not count.
    - ``review_depth``: optional non-negative int. Absent means 5.

    Status is ``ok`` when recall is defined, ``undefined`` when the common
    denominator is zero, ``gap`` when candidates or authored judgments are
    missing, and ``failed`` when the payload is malformed.
    """
    if not isinstance(inputs, dict):
        return _result(
            "failed",
            _metric(None),
            {},
            {"candidates_synthesized": False},
            [_gap(_GAP_INVALID, "inputs must be a mapping")],
        )

    gaps = []
    parameters: dict[str, object] = {"default_review_depth": DEFAULT_REVIEW_DEPTH}
    provenance = {
        "concept": "c18_stable_order_reference",
        "similarity_order": "supplied",
        "reference_order": "stable_ascending_nct_id",
        "relevance": "authored_references",
        "candidates_synthesized": False,
    }

    depth, depth_gap, depth_failed = _review_depth(inputs)
    parameters["review_depth"] = depth
    if depth_failed:
        gaps.append(depth_failed)
        return _result("failed", _metric(depth), parameters, provenance, gaps)
    if depth_gap:
        gaps.append(depth_gap)

    scoped, scoped_gaps, scoped_failed = _scoped_studies(inputs.get("scoped_studies", None), "scoped_studies" in inputs)
    gaps.extend(scoped_gaps)
    if scoped_failed:
        gaps.append(scoped_failed)
        return _result("failed", _metric(depth), parameters, provenance, gaps)

    supplied, order_gaps, order_failed = _similarity_order(
        inputs.get("similarity_order", None),
        "similarity_order" in inputs,
    )
    gaps.extend(order_gaps)
    if order_failed:
        gaps.append(order_failed)
        return _result("failed", _metric(depth), parameters, provenance, gaps)

    references, reference_gaps, reference_failed = _relevance(
        inputs.get("relevance_references", None),
        "relevance_references" in inputs,
    )
    gaps.extend(reference_gaps)
    if reference_failed:
        gaps.append(reference_failed)
        return _result("failed", _metric(depth), parameters, provenance, gaps)

    if scoped is not None:
        provenance["scoped_nct_ids"] = [row["nct_id"] for row in scoped]
    if supplied is not None:
        provenance["supplied_similarity_order"] = list(supplied)

    if scoped is not None and supplied is not None:
        scoped_ids = [row["nct_id"] for row in scoped]
        if len(supplied) != len(scoped_ids) or set(supplied) != set(scoped_ids):
            missing = [nct_id for nct_id in scoped_ids if nct_id not in set(supplied)]
            extra = [nct_id for nct_id in supplied if nct_id not in set(scoped_ids)]
            detail = (
                "similarity order is not the identical scoped set; "
                "missing candidates were not synthesized"
            )
            if missing:
                detail += f"; absent from similarity order: {', '.join(missing)}"
            if extra:
                detail += f"; not in scoped studies: {', '.join(extra)}"
            gaps.append(_gap(_GAP_INCOMPLETE, detail))
        else:
            provenance["reference_order_nct_ids"] = _reference_order(scoped_ids)

    if scoped is not None and references is not None:
        scoped_ids = {row["nct_id"] for row in scoped}
        outside = [
            nct_id
            for nct_id, row in references.items()
            if row["authored"] and nct_id not in scoped_ids
        ]
        if outside:
            gaps.append(_gap(
                _GAP_INCOMPLETE,
                "authored relevance names studies absent from the scoped set; "
                "those candidates were not synthesized: " + ", ".join(sorted(outside)),
            ))
        missing_judgments = [
            row["nct_id"]
            for row in scoped
            if row["nct_id"] not in references or not references[row["nct_id"]]["authored"]
        ]
        if missing_judgments:
            gaps.append(_gap(
                _GAP_RELEVANCE,
                "scoped studies lack an authored relevance reference: "
                + ", ".join(missing_judgments),
            ))

    if gaps:
        status = "failed" if any(item["code"] == _GAP_INVALID for item in gaps) else "gap"
        return _result(status, _metric(depth), parameters, provenance, gaps)
    if (
        scoped is None
        or supplied is None
        or references is None
        or type(depth) is not int
        or "reference_order_nct_ids" not in provenance
    ):
        return _result(
            "failed",
            _metric(depth),
            parameters,
            provenance,
            [_gap(_GAP_INVALID, "evaluation state was incomplete")],
        )

    relevant = {
        nct_id
        for nct_id, row in references.items()
        if row["authored"] and row["relevant"] is True
    }
    denominator = len(relevant)
    similarity_top = supplied[:depth]
    reference_ids = provenance["reference_order_nct_ids"]
    reference_top = reference_ids[:depth]
    similarity_numerator = sum(1 for nct_id in similarity_top if nct_id in relevant)
    reference_numerator = sum(1 for nct_id in reference_top if nct_id in relevant)
    provenance["similarity_top_nct_ids"] = list(similarity_top)
    provenance["reference_top_nct_ids"] = list(reference_top)
    provenance["relevant_nct_ids"] = sorted(relevant)

    if denominator == 0:
        return _result(
            "undefined",
            _metric(
                depth,
                similarity_numerator=0,
                reference_numerator=0,
                denominator=0,
                delta=None,
            ),
            parameters,
            provenance,
            [],
        )

    delta = (similarity_numerator - reference_numerator) / denominator
    return _result(
        "ok",
        _metric(
            depth,
            similarity_numerator=similarity_numerator,
            reference_numerator=reference_numerator,
            denominator=denominator,
            delta=delta,
        ),
        parameters,
        provenance,
        [],
    )


def _result(status, metric, parameters, provenance, gaps):
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": gaps,
    }


def _metric(depth, similarity_numerator=None, reference_numerator=None, denominator=None, delta=None):
    similarity_recall = None
    reference_recall = None
    if denominator not in (None, 0) and similarity_numerator is not None:
        similarity_recall = similarity_numerator / denominator
        reference_recall = reference_numerator / denominator
    return {
        "name": METRIC_NAME,
        "review_depth": depth,
        "similarity_numerator": similarity_numerator,
        "reference_numerator": reference_numerator,
        "denominator": denominator,
        "similarity_recall": similarity_recall,
        "reference_recall": reference_recall,
        "similarity_minus_reference_recall": delta,
    }


def _gap(code, detail):
    return {"code": code, "detail": detail}


def _review_depth(inputs):
    if "review_depth" not in inputs:
        return DEFAULT_REVIEW_DEPTH, None, None
    depth = inputs["review_depth"]
    if type(depth) is not int:
        return None, None, _gap(_GAP_INVALID, "review_depth must be a non-negative int")
    if depth < 0:
        return depth, None, _gap(_GAP_INVALID, "review_depth must be a non-negative int")
    return depth, None, None


def _nct_id(value):
    if not isinstance(value, str):
        return None
    token = value.strip().upper()
    if not token:
        return None
    return token


def _record_nct(item):
    if isinstance(item, str):
        return _nct_id(item), None
    if isinstance(item, dict):
        return _nct_id(item.get("nct_id")), item
    return None, item


def _scoped_studies(raw, present):
    if not present or raw is None:
        return None, [_gap(_GAP_INCOMPLETE, "scoped studies were not supplied")], None
    if not isinstance(raw, (list, tuple)):
        return None, [], _gap(_GAP_INVALID, "scoped_studies must be a list")
    rows = []
    gaps = []
    seen = set()
    for index, item in enumerate(raw):
        nct_id, record = _record_nct(item)
        incomplete = False
        if isinstance(record, dict):
            if record.get("complete") is False or record.get("incomplete") is True:
                incomplete = True
            if "nct_id" in record and nct_id is None:
                incomplete = True
        if nct_id is None or incomplete or not isinstance(item, (str, dict)):
            gaps.append(_gap(
                _GAP_INCOMPLETE,
                f"scoped candidate {index} is incomplete; it was not synthesized",
            ))
            continue
        if nct_id in seen:
            return None, gaps, _gap(_GAP_INVALID, f"duplicate scoped NCT ID {nct_id}")
        seen.add(nct_id)
        rows.append({"nct_id": nct_id})
    if gaps:
        return None, gaps, None
    return rows, [], None


def _similarity_order(raw, present):
    if not present or raw is None:
        return None, [_gap(
            _GAP_INCOMPLETE,
            "similarity order was not supplied; a reference order was not substituted",
        )], None
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)):
        return None, [], _gap(_GAP_INVALID, "similarity_order must be a list")
    ordered = []
    seen = set()
    for index, item in enumerate(raw):
        nct_id, _record = _record_nct(item)
        if nct_id is None:
            return None, [_gap(
                _GAP_INCOMPLETE,
                f"similarity-order entry {index} has no NCT ID; it was not synthesized",
            )], None
        if nct_id in seen:
            return None, [], _gap(_GAP_INVALID, f"duplicate similarity-order NCT ID {nct_id}")
        seen.add(nct_id)
        ordered.append(nct_id)
    return ordered, [], None


def _relevance(raw, present):
    if not present or raw is None:
        return None, [_gap(_GAP_RELEVANCE, "authored relevance references were not supplied")], None
    if isinstance(raw, str) or not isinstance(raw, (list, tuple)):
        return None, [], _gap(_GAP_INVALID, "relevance_references must be a list")
    parsed = {}
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            return None, [_gap(
                _GAP_RELEVANCE,
                f"relevance reference {index} is not an authored record",
            )], None
        nct_id = _nct_id(item.get("nct_id"))
        if nct_id is None:
            return None, [_gap(
                _GAP_RELEVANCE,
                f"relevance reference {index} has no NCT ID; a candidate was not synthesized",
            )], None
        if "relevant" not in item or type(item.get("relevant")) is not bool:
            return None, [_gap(
                _GAP_RELEVANCE,
                f"relevance reference {nct_id} has no boolean authored judgment",
            )], None
        authored = True if "authored" not in item else item.get("authored")
        if type(authored) is not bool:
            return None, [], _gap(_GAP_INVALID, f"authored flag for {nct_id} must be boolean")
        row = {"relevant": item["relevant"], "authored": authored}
        if nct_id in parsed and parsed[nct_id] != row:
            return None, [], _gap(_GAP_INVALID, f"conflicting authored relevance for {nct_id}")
        parsed[nct_id] = row
    return parsed, [], None


def _reference_order(nct_ids):
    indexed = list(enumerate(nct_ids))
    indexed.sort(key=lambda pair: pair[1])
    return [nct_id for _index, nct_id in indexed]
