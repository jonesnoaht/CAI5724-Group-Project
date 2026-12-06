"""Count held-out source-profile groups used to fit evaluation preprocessing.

Concept 14. Learn preprocessing parameters from development data and carry
that same transformation into evaluation. This module audits bookkeeping for
authored synthetic profiles against a fixed saved store. It does not refit a
scaler, derive score bins, rewrite embeddings, or call the ranker.

Input schema
------------
``evaluate(inputs)`` takes one mapping. Fixture values are not clinical
references and are not corpus measurements.

Required to certify a count:

- ``held_out_groups``: list of held-out source-profile groups. Each item is
  a non-empty string group id, or a mapping with ``group_id`` and optional
  ``source_profile_id`` and ``variant_ids``. Variants collapse to the
  authored source-profile group. An explicit empty list is an empty
  denominator (status ``undefined``), not a clean zero.
- ``held_out_partition_id``: partition identifier for that held-out set.
- ``bookkeeping``: inspected evaluation bookkeeping, not an omitted key.
  ``inspected`` must be boolean ``True``. ``inspection_source`` names what
  was read. ``derivation_records`` is a list. ``absence`` may declare each
  audited kind as ``absent``, ``present``, or ``unknown``.
- ``snapshot_identity``, ``store_identity``, ``ranker_identity``,
  ``embedding_identity``: provenance for the fixed store and current ranker.
  Embedding identity is the vector model actually in use (this checkout's
  retrieval path uses ``nomic-embed-text-v1.5``). These may sit on ``inputs``
  or on ``bookkeeping``.
- ``ranking_inputs``: mapping describing the ranking path that was audited
  (for example raw cosine inside the saved-store scope). This check does not
  execute that path.

Optional:

- ``development_groups``: source-profile groups in the development partition,
  same item shape as ``held_out_groups``.
- ``development_partition_id``
- ``group_membership``: mapping of variant or alias id to canonical
  source-profile group id. Entries on group items are added for this call
  only.
- ``source_profiles``: extra authored source-profile ids to record.
- ``adapter``, ``retrieve``, or any other callable: ignored. This function
  does not call them.

A derivation record:

- ``record_id``: non-empty string, unique in the bookkeeping list.
- ``kind``: ``evaluation_normalization`` or ``score_bin_boundaries``
  (aliases: ``normalization``, ``eval_normalization``,
  ``score_normalization``, ``evaluation_side_normalization``,
  ``score_bins``, ``score_bin``, ``bin_boundaries``,
  ``data_derived_score_bins``). Any other kind is out of scope only when
  ``out_of_scope`` is boolean ``True``; otherwise the kind is unresolved.
- ``role``: ``fit`` (aliases ``fitted``, ``used``), ``not_used`` (aliases
  ``unused``, ``documented_not_used``), or ``absent`` (aliases ``none``,
  ``not_present``).
- ``provenance``: ``documented`` (alias ``known``) or ``unknown``.
- ``fitting_groups``: list of group or variant ids consumed by a fit.
  Required for ``fit`` and ``not_used``. ``not_used`` must be an explicit
  empty list. Omitted or null fitting groups on a relevant record are
  unknown provenance, not zero.
- ``applied_to_evaluation``: optional boolean, recorded and not scored.
- ``statement``: optional text carried into the returned record.

Absence is an inspected statement, not a missing key. Both audited kinds
must be explicitly ``absent`` (via ``bookkeeping.absence`` or an ``absent``
record) before a zero can mean "no such transformation." An empty
``derivation_records`` list with no absence declaration is a gap.

Output fields
-------------
``concept_id``, ``status`` (``ok``, ``gap``, ``undefined``, ``failed``),
``metric`` (``name``, ``numerator``, ``denominator``, ``value``, ``unit``,
``certified``), ``parameters``, ``provenance``, ``gaps``, ``finding``,
``statement``, ``derivation_records``, ``overlapping_groups``.

``metric.value`` is the distinct held-out source-profile group count.
Clean documented bookkeeping requires 0. A positive certified count is
``failed``. Unknown or missing derivation provenance is ``gap`` and
``metric.value`` is null, never a zero. An empty held-out set with
otherwise complete bookkeeping is ``undefined``.

``finding`` is one of ``clean``, ``leaky``, ``documented_not_used``,
``no_transformation``, ``unknown_provenance``, ``missing_bookkeeping``,
``empty_held_out``, ``bookkeeping_contradiction``, ``missing_provenance``,
``invalid_input``.

Necessary references
--------------------
Inspected evaluation bookkeeping for normalization fits and data-derived
score-bin boundaries; held-out source-profile groups with variant-to-profile
mapping; partition identifiers; snapshot, store, ranker, and embedding
identities. Do not infer relevance labels, partitions, or fitting groups
from current ranking outputs.

A reading of this checkout (not performed by ``evaluate``) found no
evaluation-side normalization fit and no data-derived score-bin boundaries:
``notebooks/evaluation.ipynb`` does not fit a scaler or bins;
``src/eligibility_store.py`` ``retrieve_for_profile`` ranks raw cosine
similarity; ``src/ranking.py`` does not derive evaluation score bins. A
caller who repeats that inspection passes explicit ``absence`` values.
Omitting those keys is a gap, not that zero.

Costly-operation guard
----------------------
Importing this module does not scan the store, call a model, or write a
file. ``evaluate`` does not embed, open SQLite, scan the corpus, write
files, or call adapters. Whole-store embedding is out of scope and must
not be started from this function.

Bounded example (test fixture, not a corpus result)::

    evaluate({
        "held_out_partition_id": "fixture-held-out",
        "held_out_groups": ["fixture-profile-b"],
        "development_partition_id": "fixture-development",
        "development_groups": ["fixture-profile-a"],
        "snapshot_identity": "fixture-snapshot",
        "store_identity": "fixture-store",
        "ranker_identity": "fixture-current-ranker",
        "embedding_identity": "nomic-embed-text-v1.5",
        "ranking_inputs": {"score": "raw cosine", "executed": False},
        "bookkeeping": {
            "inspected": True,
            "inspection_source": "fixture bookkeeping",
            "absence": {
                "evaluation_normalization": "present",
                "score_bin_boundaries": "absent",
            },
            "derivation_records": [{
                "record_id": "fixture-norm",
                "kind": "evaluation_normalization",
                "role": "fit",
                "provenance": "documented",
                "fitting_groups": ["fixture-profile-a"],
            }],
        },
    })
"""

from __future__ import annotations

from typing import Any, Mapping

CONCEPT_ID = 14
METRIC_NAME = "held_out_source_profile_groups_used_in_evaluation_derivation"
AUDITED_KINDS = ("evaluation_normalization", "score_bin_boundaries")

_KIND_ALIASES = {
    "evaluation_normalization": "evaluation_normalization",
    "normalization": "evaluation_normalization",
    "eval_normalization": "evaluation_normalization",
    "score_normalization": "evaluation_normalization",
    "evaluation_side_normalization": "evaluation_normalization",
    "score_bin_boundaries": "score_bin_boundaries",
    "score_bins": "score_bin_boundaries",
    "score_bin": "score_bin_boundaries",
    "bin_boundaries": "score_bin_boundaries",
    "data_derived_score_bins": "score_bin_boundaries",
}
_ROLE_ALIASES = {
    "fit": "fit",
    "fitted": "fit",
    "used": "fit",
    "not_used": "not_used",
    "unused": "not_used",
    "documented_not_used": "not_used",
    "absent": "absent",
    "none": "absent",
    "not_present": "absent",
}
_PROVENANCE_ALIASES = {
    "documented": "documented",
    "known": "documented",
    "unknown": "unknown",
    "missing": "unknown",
}
_ABSENCE_VALUES = ("absent", "present", "unknown")
_REQUIRED_IDENTITY_FIELDS = (
    "snapshot_identity",
    "store_identity",
    "ranker_identity",
    "embedding_identity",
    "ranking_inputs",
    "held_out_partition_id",
)
_MISSING = object()

__all__ = ["CONCEPT_ID", "evaluate"]


def evaluate(inputs: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Audit held-out groups used in evaluation normalization or score bins.

    See the module docstring for the input schema, output fields, and the
    costly-operation guard. This function does not call callables found in
    ``inputs`` and does not read or write files.
    """
    parameters = _parameters()
    if not isinstance(inputs, Mapping):
        return _finish(
            status="gap",
            finding="invalid_input",
            statement=(
                "Evaluation inputs must be a mapping of inspected bookkeeping "
                "and held-out source-profile groups. A missing mapping is not "
                "a zero count."
            ),
            parameters=parameters,
            provenance=_empty_provenance(),
            gaps=[_gap("invalid_input", "inputs is not a mapping")],
            metric=_metric(None, None, False, None),
        )

    data = dict(inputs)
    bookkeeping = data.get("bookkeeping", _MISSING)
    provenance = _provenance(data, bookkeeping if isinstance(bookkeeping, Mapping) else None)
    identity_gaps = _identity_gaps(provenance)

    if bookkeeping is _MISSING or bookkeeping is None or not isinstance(bookkeeping, Mapping):
        gaps = [_gap(
            "missing_bookkeeping",
            "evaluation bookkeeping was not supplied; omission is not a zero count",
        )]
        gaps.extend(identity_gaps)
        return _finish(
            status="gap",
            finding="missing_bookkeeping",
            statement=(
                "Evaluation bookkeeping was not inspected. A missing record "
                "is not a zero count of held-out groups used in normalization "
                "or score-bin derivation."
            ),
            parameters=parameters,
            provenance=provenance,
            gaps=gaps,
            metric=_metric(None, None, False, None),
        )
    if bookkeeping.get("inspected") is not True:
        gaps = [_gap(
            "bookkeeping_not_inspected",
            "bookkeeping.inspected is not true; an uninspected record is not a zero count",
        )]
        gaps.extend(identity_gaps)
        return _finish(
            status="gap",
            finding="missing_bookkeeping",
            statement=(
                "Evaluation bookkeeping was not inspected. A missing record "
                "is not a zero count of held-out groups used in normalization "
                "or score-bin derivation."
            ),
            parameters=parameters,
            provenance=provenance,
            gaps=gaps,
            metric=_metric(None, None, False, None),
        )

    held_raw = data.get("held_out_groups", _MISSING)
    if held_raw is _MISSING or not isinstance(held_raw, list):
        gaps = [_gap(
            "missing_held_out_groups",
            "held_out_groups must be an explicit list; omission is not a zero count",
        )]
        gaps.extend(identity_gaps)
        return _finish(
            status="gap",
            finding="invalid_input",
            statement=(
                "Held-out source-profile groups were not supplied. The overlap "
                "count is not certified, and a missing group list is not zero."
            ),
            parameters=parameters,
            provenance=provenance,
            gaps=gaps,
            metric=_metric(None, None, False, None),
        )

    membership, group_gaps, held_ids, source_ids = _index_partitions(data, held_raw)
    provenance["source_profile_ids"] = source_ids
    provenance["held_out_group_ids"] = held_ids
    if group_gaps:
        group_gaps.extend(identity_gaps)
        return _finish(
            status="gap",
            finding="unknown_provenance",
            statement=(
                "Source-profile group identity could not be resolved. The "
                "held-out overlap count is not certified, and unresolved "
                "identities are not a zero."
            ),
            parameters=parameters,
            provenance=provenance,
            gaps=group_gaps,
            metric=_metric(None, len(held_ids) if held_ids else None, False, None),
        )

    parsed, parse_gaps, ignored = _parse_records(bookkeeping, membership, set(held_ids))
    provenance["ignored_records"] = ignored
    if parse_gaps:
        observed = _overlaps_from_parsed(parsed, set(held_ids))
        parse_gaps.extend(identity_gaps)
        return _finish(
            status="gap",
            finding=_gap_finding(parse_gaps),
            statement=(
                "Derivation provenance is unknown or the bookkeeping "
                "contradicts itself. The held-out overlap count is not "
                "certified, and missing or unknown records are not a zero."
            ),
            parameters=parameters,
            provenance=provenance,
            gaps=parse_gaps,
            metric=_metric(None, len(held_ids), False, None),
            derivation_records=[_public_record(item) for item in parsed],
            overlapping_groups=observed,
        )

    if identity_gaps:
        return _finish(
            status="gap",
            finding="missing_provenance",
            statement=(
                "Snapshot, store, ranker, embedding, partition, or ranking-input "
                "identity is missing. The overlap count is not certified, "
                "including not certified as zero."
            ),
            parameters=parameters,
            provenance=provenance,
            gaps=identity_gaps,
            metric=_metric(None, len(held_ids), False, None),
            derivation_records=[_public_record(item) for item in parsed],
            overlapping_groups=_overlaps_from_parsed(parsed, set(held_ids)),
        )

    kind_states, state_gaps = _kind_states(bookkeeping, parsed)
    if state_gaps:
        return _finish(
            status="gap",
            finding=_gap_finding(state_gaps),
            statement=(
                "Derivation provenance is unknown. The held-out overlap count "
                "is not certified, and missing or unknown records are not a zero."
            ),
            parameters=parameters,
            provenance=provenance,
            gaps=state_gaps,
            metric=_metric(None, len(held_ids), False, None),
            derivation_records=[_public_record(item) for item in parsed],
            overlapping_groups=_overlaps_from_parsed(parsed, set(held_ids)),
        )

    overlapping = _overlaps_from_parsed(parsed, set(held_ids))
    numerator = len(overlapping)
    denominator = len(held_ids)
    records_out = [_public_record(item) for item in parsed]

    if denominator == 0:
        return _finish(
            status="undefined",
            finding="empty_held_out",
            statement=(
                "The held-out source-profile group set is empty, so the "
                "leakage denominator is undefined. Overlap is not reported "
                "as a clean zero."
            ),
            parameters=parameters,
            provenance=provenance,
            gaps=[_gap(
                "empty_denominator",
                "held-out source-profile group count is 0",
            )],
            metric=_metric(0, 0, False, None),
            derivation_records=records_out,
            overlapping_groups=[],
        )

    if numerator > 0:
        return _finish(
            status="failed",
            finding="leaky",
            statement=(
                "Held-out source-profile groups were used to fit evaluation "
                "normalization or derive score-bin boundaries. "
                f"Count: {numerator}. Clean documented bookkeeping requires 0."
            ),
            parameters=parameters,
            provenance=provenance,
            gaps=[],
            metric=_metric(numerator, denominator, True, numerator),
            derivation_records=records_out,
            overlapping_groups=overlapping,
        )

    finding, statement = _clean_statement(kind_states, numerator)
    return _finish(
        status="ok",
        finding=finding,
        statement=statement,
        parameters=parameters,
        provenance=provenance,
        gaps=[],
        metric=_metric(numerator, denominator, True, numerator),
        derivation_records=records_out,
        overlapping_groups=[],
    )


def _parameters() -> dict[str, Any]:
    return {
        "audited_transformation_kinds": list(AUDITED_KINDS),
        "clean_count_required": 0,
        "count_definition": (
            "distinct held-out source-profile groups used to fit evaluation "
            "normalization or to derive score-bin boundaries"
        ),
        "variant_policy": "all variants stay with their authored source-profile group",
        "zero_basis": "inspected bookkeeping only; missing metadata is not zero",
        "prespecified": True,
    }


def _metric(
    numerator: int | None,
    denominator: int | None,
    certified: bool,
    value: int | None,
) -> dict[str, Any]:
    return {
        "name": METRIC_NAME,
        "numerator": numerator,
        "denominator": denominator,
        "value": value,
        "unit": "held_out_source_profile_groups",
        "certified": certified,
    }


def _gap(code: str, message: str, **extra: Any) -> dict[str, Any]:
    item = {"code": code, "message": message}
    item.update(extra)
    return item


def _empty_provenance() -> dict[str, Any]:
    provenance = {
        "source_profile_ids": [],
        "held_out_group_ids": [],
        "held_out_partition_id": None,
        "development_partition_id": None,
        "reference_identifiers": [],
        "snapshot_identity": None,
        "store_identity": None,
        "ranker_identity": None,
        "embedding_identity": None,
        "ranking_inputs": None,
        "bookkeeping_inspected": False,
        "inspection_source": None,
        "audited_kinds": list(AUDITED_KINDS),
        "ignored_records": [],
    }
    return provenance


def _pick(data: Mapping[str, Any], bookkeeping: Mapping[str, Any] | None, *keys: str) -> Any:
    for source in (data, bookkeeping):
        if not isinstance(source, Mapping):
            continue
        for key in keys:
            if key in source and source[key] not in (None, ""):
                return source[key]
    return None


def _provenance(data: Mapping[str, Any], bookkeeping: Mapping[str, Any] | None) -> dict[str, Any]:
    provenance = _empty_provenance()
    provenance["bookkeeping_inspected"] = (
        isinstance(bookkeeping, Mapping) and bookkeeping.get("inspected") is True
    )
    if isinstance(bookkeeping, Mapping):
        provenance["inspection_source"] = bookkeeping.get("inspection_source")
    provenance["snapshot_identity"] = _pick(data, bookkeeping, "snapshot_identity")
    provenance["store_identity"] = _pick(data, bookkeeping, "store_identity")
    provenance["ranker_identity"] = _pick(data, bookkeeping, "ranker_identity")
    provenance["embedding_identity"] = _pick(
        data, bookkeeping, "embedding_identity", "model_identity", "vector_identity"
    )
    ranking_inputs = _pick(data, bookkeeping, "ranking_inputs")
    provenance["ranking_inputs"] = ranking_inputs if isinstance(ranking_inputs, Mapping) else ranking_inputs
    provenance["held_out_partition_id"] = _pick(data, bookkeeping, "held_out_partition_id")
    provenance["development_partition_id"] = _pick(data, bookkeeping, "development_partition_id")
    references = []
    for key in ("held_out_partition_id", "development_partition_id"):
        value = provenance[key]
        if isinstance(value, str) and value.strip():
            references.append(value.strip())
    extra_refs = data.get("reference_identifiers")
    if isinstance(extra_refs, list):
        for item in extra_refs:
            if isinstance(item, str) and item.strip() and item.strip() not in references:
                references.append(item.strip())
    provenance["reference_identifiers"] = references
    return provenance


def _identity_gaps(provenance: Mapping[str, Any]) -> list[dict[str, Any]]:
    gaps = []
    for field in _REQUIRED_IDENTITY_FIELDS:
        value = provenance.get(field)
        if field == "ranking_inputs":
            if not isinstance(value, Mapping):
                gaps.append(_gap(
                    "missing_provenance",
                    "ranking_inputs must be a mapping describing the audited ranking path",
                    field=field,
                ))
            continue
        if not isinstance(value, str) or not value.strip():
            gaps.append(_gap(
                "missing_provenance",
                f"{field} is required to identify the audited store and ranker",
                field=field,
            ))
    return gaps


def _index_partitions(
    data: Mapping[str, Any],
    held_raw: list[Any],
) -> tuple[dict[str, str], list[dict[str, Any]], list[str], list[str]]:
    membership: dict[str, str] = {}
    supplied = data.get("group_membership")
    gaps: list[dict[str, Any]] = []
    if supplied is not None:
        if not isinstance(supplied, Mapping):
            return {}, [_gap("invalid_input", "group_membership must be a mapping")], [], []
        for alias, group_id in supplied.items():
            if not isinstance(alias, str) or not isinstance(group_id, str):
                gaps.append(_gap(
                    "unknown_provenance",
                    "group_membership keys and values must be strings",
                ))
                continue
            if not alias.strip() or not group_id.strip():
                gaps.append(_gap("unknown_provenance", "group_membership contains an empty id"))
                continue
            membership[alias.strip()] = group_id.strip()
    if gaps:
        return membership, gaps, [], []

    held_ids: list[str] = []
    source_ids: list[str] = []

    def add_source(source_id: str) -> None:
        if source_id not in source_ids:
            source_ids.append(source_id)

    def consume(entries: Any, label: str) -> list[str] | None:
        if entries is None:
            return []
        if not isinstance(entries, list):
            gaps.append(_gap("invalid_input", f"{label} must be a list"))
            return None
        found: list[str] = []
        for index, entry in enumerate(entries):
            parsed = _parse_group_entry(entry, membership, gaps, f"{label}[{index}]")
            if parsed is None:
                continue
            group_id, source_id, aliases = parsed
            membership.setdefault(group_id, group_id)
            membership.setdefault(source_id, group_id)
            for alias in aliases:
                membership[alias] = group_id
            if group_id not in found:
                found.append(group_id)
            add_source(source_id)
        return found

    held_found = consume(held_raw, "held_out_groups")
    development_found = consume(data.get("development_groups"), "development_groups")
    if held_found is None or development_found is None or gaps:
        return membership, gaps, held_found or [], source_ids
    held_ids = held_found
    extra_profiles = data.get("source_profiles")
    if extra_profiles is not None:
        if not isinstance(extra_profiles, list):
            gaps.append(_gap("invalid_input", "source_profiles must be a list"))
        else:
            for item in extra_profiles:
                if not isinstance(item, str) or not item.strip():
                    gaps.append(_gap("invalid_input", "source_profiles entries must be non-empty strings"))
                else:
                    add_source(item.strip())
    return membership, gaps, held_ids, source_ids


def _parse_group_entry(
    entry: Any,
    membership: dict[str, str],
    gaps: list[dict[str, Any]],
    where: str,
) -> tuple[str, str, list[str]] | None:
    if isinstance(entry, str):
        if not entry.strip():
            gaps.append(_gap("unknown_provenance", f"{where} is an empty group id"))
            return None
        group_id = entry.strip()
        return group_id, group_id, [group_id]
    if not isinstance(entry, Mapping):
        gaps.append(_gap("invalid_input", f"{where} must be a string or mapping"))
        return None
    raw_group = entry.get("group_id", entry.get("source_profile_id"))
    if not isinstance(raw_group, str) or not raw_group.strip():
        gaps.append(_gap("unknown_provenance", f"{where} has no group_id"))
        return None
    group_id = raw_group.strip()
    raw_source = entry.get("source_profile_id", group_id)
    if not isinstance(raw_source, str) or not raw_source.strip():
        gaps.append(_gap("unknown_provenance", f"{where} has no source_profile_id"))
        return None
    source_id = raw_source.strip()
    aliases = [group_id, source_id]
    raw_variants = entry.get("variant_ids", [])
    if raw_variants is None:
        raw_variants = []
    if not isinstance(raw_variants, list):
        gaps.append(_gap("invalid_input", f"{where}.variant_ids must be a list"))
        return None
    for variant in raw_variants:
        if not isinstance(variant, str) or not variant.strip():
            gaps.append(_gap("unknown_provenance", f"{where} has an empty variant id"))
            return None
        aliases.append(variant.strip())
    membership[group_id] = group_id
    return group_id, source_id, aliases


def _parse_records(
    bookkeeping: Mapping[str, Any],
    membership: dict[str, str],
    held_ids: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    raw_records = bookkeeping.get("derivation_records", _MISSING)
    if raw_records is _MISSING:
        raw_records = []
    if not isinstance(raw_records, list):
        return [], [_gap("invalid_input", "derivation_records must be a list")], []

    parsed: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    ignored: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for index, raw in enumerate(raw_records):
        where = f"derivation_records[{index}]"
        if not isinstance(raw, Mapping):
            gaps.append(_gap("invalid_input", f"{where} must be a mapping"))
            continue
        record_id = raw.get("record_id")
        if not isinstance(record_id, str) or not record_id.strip():
            gaps.append(_gap("unknown_provenance", f"{where} has no record_id", index=index))
            continue
        record_id = record_id.strip()
        if record_id in seen_ids:
            gaps.append(_gap(
                "bookkeeping_contradiction",
                f"duplicate derivation record_id {record_id}",
                record_id=record_id,
            ))
            continue
        seen_ids.add(record_id)
        kind_token = raw.get("kind")
        if not isinstance(kind_token, str) or not kind_token.strip():
            gaps.append(_gap(
                "unknown_provenance",
                f"{record_id} has no kind",
                record_id=record_id,
            ))
            continue
        canonical_kind = _KIND_ALIASES.get(kind_token.strip())
        if canonical_kind is None:
            if raw.get("out_of_scope") is True:
                ignored.append({
                    "record_id": record_id,
                    "kind": kind_token.strip(),
                    "reason": "out_of_scope",
                })
                continue
            gaps.append(_gap(
                "unknown_provenance",
                f"{record_id} kind {kind_token.strip()} is not an audited transformation "
                "and is not marked out_of_scope",
                record_id=record_id,
            ))
            continue
        role_token = raw.get("role")
        role = _ROLE_ALIASES.get(role_token) if isinstance(role_token, str) else None
        if role is None:
            gaps.append(_gap(
                "unknown_provenance",
                f"{record_id} role is missing or not fit, not_used, or absent",
                record_id=record_id,
            ))
            continue
        provenance_token = raw.get("provenance")
        provenance = (
            _PROVENANCE_ALIASES.get(provenance_token)
            if isinstance(provenance_token, str)
            else None
        )
        if provenance is None:
            gaps.append(_gap(
                "unknown_provenance",
                f"{record_id} provenance is missing",
                record_id=record_id,
            ))
            continue
        if provenance == "unknown":
            gaps.append(_gap(
                "unknown_provenance",
                f"{record_id} derivation provenance is unknown",
                record_id=record_id,
            ))
            parsed.append(_stub_record(raw, record_id, canonical_kind, role, "unknown"))
            continue

        fitting_raw = raw.get("fitting_groups", _MISSING)
        if role == "absent":
            fitting_groups: list[str] = []
            if fitting_raw not in (_MISSING, None, []):
                gaps.append(_gap(
                    "bookkeeping_contradiction",
                    f"{record_id} is absent but lists fitting groups",
                    record_id=record_id,
                ))
                continue
        else:
            if fitting_raw is _MISSING or fitting_raw is None:
                gaps.append(_gap(
                    "unknown_provenance",
                    f"{record_id} fitting groups are unknown",
                    record_id=record_id,
                ))
                parsed.append(_stub_record(raw, record_id, canonical_kind, role, "documented"))
                continue
            if not isinstance(fitting_raw, list):
                gaps.append(_gap(
                    "invalid_input",
                    f"{record_id} fitting_groups must be a list",
                    record_id=record_id,
                ))
                continue
            resolved, resolve_gaps = _resolve_fitting_groups(
                fitting_raw, membership, held_ids, record_id
            )
            if resolve_gaps:
                gaps.extend(resolve_gaps)
                parsed.append(_stub_record(raw, record_id, canonical_kind, role, "documented"))
                continue
            if role == "not_used" and resolved:
                gaps.append(_gap(
                    "bookkeeping_contradiction",
                    f"{record_id} is not_used but lists fitting groups",
                    record_id=record_id,
                ))
                parsed.append({
                    "record_id": record_id,
                    "kind": canonical_kind,
                    "role": role,
                    "provenance": "documented",
                    "fitting_groups": resolved,
                    "overlapping_held_out_groups": [item for item in resolved if item in held_ids],
                    "applied_to_evaluation": raw.get("applied_to_evaluation"),
                    "statement": raw.get("statement"),
                })
                continue
            fitting_groups = resolved

        overlap = [item for item in fitting_groups if item in held_ids]
        parsed.append({
            "record_id": record_id,
            "kind": canonical_kind,
            "role": role,
            "provenance": "documented",
            "fitting_groups": fitting_groups,
            "overlapping_held_out_groups": overlap,
            "applied_to_evaluation": raw.get("applied_to_evaluation"),
            "statement": raw.get("statement") if isinstance(raw.get("statement"), str) else None,
        })
    return parsed, gaps, ignored


def _stub_record(
    raw: Mapping[str, Any],
    record_id: str,
    kind: str,
    role: str,
    provenance: str,
) -> dict[str, Any]:
    return {
        "record_id": record_id,
        "kind": kind,
        "role": role,
        "provenance": provenance,
        "fitting_groups": [],
        "overlapping_held_out_groups": [],
        "applied_to_evaluation": raw.get("applied_to_evaluation"),
        "statement": raw.get("statement") if isinstance(raw.get("statement"), str) else None,
    }


def _resolve_fitting_groups(
    fitting_raw: list[Any],
    membership: dict[str, str],
    held_ids: set[str],
    record_id: str,
) -> tuple[list[str], list[dict[str, Any]]]:
    resolved: list[str] = []
    gaps: list[dict[str, Any]] = []
    for index, token in enumerate(fitting_raw):
        if not isinstance(token, str) or not token.strip():
            gaps.append(_gap(
                "unknown_provenance",
                f"{record_id} fitting group {index} is not a string id",
                record_id=record_id,
            ))
            continue
        token = token.strip()
        if token in membership:
            canonical = membership[token]
        elif token in held_ids:
            canonical = token
        else:
            gaps.append(_gap(
                "unknown_provenance",
                f"{record_id} fitting id {token} is not a known source-profile group or variant",
                record_id=record_id,
                fitting_id=token,
            ))
            continue
        if canonical not in resolved:
            resolved.append(canonical)
    return resolved, gaps


def _kind_states(
    bookkeeping: Mapping[str, Any],
    parsed: list[dict[str, Any]],
) -> tuple[dict[str, str], list[dict[str, Any]]]:
    declared = bookkeeping.get("absence", {})
    if declared is None:
        declared = {}
    if not isinstance(declared, Mapping):
        return {}, [_gap("invalid_input", "bookkeeping.absence must be a mapping")]
    gaps: list[dict[str, Any]] = []
    states: dict[str, str] = {}
    for kind in AUDITED_KINDS:
        flag = declared.get(kind)
        if flag is not None and flag not in _ABSENCE_VALUES:
            gaps.append(_gap(
                "invalid_input",
                f"absence.{kind} must be absent, present, or unknown",
                kind=kind,
            ))
            continue
        records = [item for item in parsed if item["kind"] == kind and item["provenance"] == "documented"]
        roles = {item["role"] for item in records}
        if flag == "unknown":
            gaps.append(_gap(
                "unknown_provenance",
                f"{kind} absence declaration is unknown",
                kind=kind,
            ))
            states[kind] = "unknown"
            continue
        if "fit" in roles and flag == "absent":
            gaps.append(_gap(
                "bookkeeping_contradiction",
                f"{kind} is declared absent but a fit record exists",
                kind=kind,
            ))
            states[kind] = "contradiction"
            continue
        if "not_used" in roles and flag == "absent":
            gaps.append(_gap(
                "bookkeeping_contradiction",
                f"{kind} is declared absent but a not_used record exists",
                kind=kind,
            ))
            states[kind] = "contradiction"
            continue
        if "fit" in roles:
            if flag == "present" or flag is None:
                states[kind] = "fit"
            else:
                states[kind] = "fit"
            continue
        if "not_used" in roles:
            if flag == "present" or flag is None:
                states[kind] = "not_used"
            else:
                gaps.append(_gap(
                    "bookkeeping_contradiction",
                    f"{kind} declaration {flag} does not match not_used records",
                    kind=kind,
                ))
            continue
        if flag == "absent" or "absent" in roles:
            states[kind] = "absent"
            continue
        if flag == "present":
            gaps.append(_gap(
                "unknown_provenance",
                f"{kind} is declared present but no derivation record was inspected",
                kind=kind,
            ))
            continue
        gaps.append(_gap(
            "unknown_provenance",
            f"{kind} has no inspected derivation record and no explicit absence statement",
            kind=kind,
        ))
    return states, gaps


def _overlaps_from_parsed(
    parsed: list[dict[str, Any]],
    held_ids: set[str],
) -> list[dict[str, Any]]:
    by_group: dict[str, dict[str, Any]] = {}
    for record in parsed:
        if record.get("role") != "fit" or record.get("provenance") != "documented":
            continue
        for group_id in record.get("overlapping_held_out_groups") or []:
            if group_id not in held_ids:
                continue
            slot = by_group.setdefault(group_id, {
                "group_id": group_id,
                "source_profile_id": group_id,
                "kinds": [],
                "derivation_record_ids": [],
            })
            if record["kind"] not in slot["kinds"]:
                slot["kinds"].append(record["kind"])
            if record["record_id"] not in slot["derivation_record_ids"]:
                slot["derivation_record_ids"].append(record["record_id"])
    overlapping = []
    for group_id in sorted(by_group):
        slot = by_group[group_id]
        slot["kinds"] = sorted(slot["kinds"])
        slot["derivation_record_ids"] = sorted(slot["derivation_record_ids"])
        overlapping.append(slot)
    return overlapping


def _public_record(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "record_id": item["record_id"],
        "kind": item["kind"],
        "role": item["role"],
        "provenance": item["provenance"],
        "fitting_groups": list(item.get("fitting_groups") or []),
        "overlapping_held_out_groups": list(item.get("overlapping_held_out_groups") or []),
        "applied_to_evaluation": item.get("applied_to_evaluation"),
        "statement": item.get("statement"),
    }


def _clean_statement(kind_states: Mapping[str, str], numerator: int) -> tuple[str, str]:
    values = [kind_states[kind] for kind in AUDITED_KINDS]
    if any(state == "fit" for state in values):
        return "clean", (
            "Inspected bookkeeping documents fits whose source-profile groups "
            "are disjoint from the held-out partition. Held-out source-profile "
            f"groups used in evaluation normalization or score-bin derivation: {numerator}."
        )
    if any(state == "not_used" for state in values):
        return "documented_not_used", (
            "Inspected bookkeeping documents evaluation normalization or "
            "score-bin boundaries that were not used to fit parameters. No "
            "held-out source-profile group was used in a fit. Count: "
            f"{numerator}."
        )
    return "no_transformation", (
        "Inspected bookkeeping states that no evaluation-side normalization "
        "and no data-derived score-bin boundaries exist. The zero count is "
        "based on that inspected bookkeeping, not on missing metadata."
    )


def _gap_finding(gaps: list[dict[str, Any]]) -> str:
    codes = {item.get("code") for item in gaps}
    if "bookkeeping_contradiction" in codes and "unknown_provenance" not in codes:
        return "bookkeeping_contradiction"
    if "missing_provenance" in codes and codes <= {"missing_provenance"}:
        return "missing_provenance"
    return "unknown_provenance"


def _finish(
    *,
    status: str,
    finding: str,
    statement: str,
    parameters: dict[str, Any],
    provenance: dict[str, Any],
    gaps: list[dict[str, Any]],
    metric: dict[str, Any],
    derivation_records: list[dict[str, Any]] | None = None,
    overlapping_groups: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": parameters,
        "provenance": provenance,
        "gaps": gaps,
        "finding": finding,
        "statement": statement,
        "derivation_records": derivation_records or [],
        "overlapping_groups": overlapping_groups or [],
    }
