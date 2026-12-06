"""Concept 12: source-profile groups shared across development and held-out partitions.

This check counts authored source-profile groups that a proposed split places on
both the development side and the held-out side. Every variant stays with the
source profile named in the supplied grouping records. Variant ids are not
parsed into profiles, and no historical partition is created when partition
records are absent.

Input schema
------------
``inputs`` is a mapping. This function reads only that mapping.

source_groups:
    Authored association of each variant with one source profile. Accepted
    forms:

    - a list of ``{"variant_id": str, "source_profile_id": str}``
    - a list of ``{"source_profile_id": str, "variant_ids": [str, ...]}``
    - a mapping ``{variant_id: source_profile_id}``

    ``case_id`` is an alias of ``variant_id``. ``profile_id`` is an alias of
    ``source_profile_id``. ``None`` or a missing key means the records are
    unavailable.

partitions:
    Proposed development / held-out splits. A list of mappings, or one mapping,
    each with:

    - ``partition_id`` (str)
    - ``development_id`` (str) and ``held_out_id`` (str), distinct
    - ``development`` and ``held_out``: lists of variant ids already associated
      with a source profile. An explicit empty list is an observed empty side.
      A missing list means that side was not recorded.

    ``None``, a missing key, or a non-record value means partition records are
    unavailable. This module does not substitute a historical partition.

context:
    Optional mapping copied into provenance when the caller already has it:
    ``snapshot_identity``, ``store_identity``, ``ranker_identity``,
    ``model_identity``, ``vector_identity``, ``ranking_inputs``. The same keys
    may sit on ``inputs`` itself. They are not looked up.

Output fields
-------------
concept_id:
    ``"12"``.
status:
    ``ok`` when the overlap count is defined, including a measured overlap
    greater than zero. ``gap`` when source-group or partition records are
    unavailable or a partition member has no authored source profile.
    ``undefined`` when the independent-profile denominator is zero.
    ``failed`` when a supplied record breaks an invariant: one variant mapped
    to two source profiles, one variant listed on both sides of a partition,
    or development and held-out identifiers that are not distinct.
metric:
    ``name``, ``numerator`` (distinct shared source-profile groups),
    ``denominator`` (distinct source profiles represented in the examined
    partitions), and ``value`` (numerator / denominator). Numerator and
    denominator are ``None`` when the count was not made.
parameters:
    The prespecified grouping and overlap rule. Not chosen from the outcome.
provenance:
    Source-profile ids, partition identifiers, and any supplied snapshot,
    store, ranker, model, or vector identity. ``historical_partition_invented``
    is always false.
gaps:
    Missing inputs needed to complete the check. Empty when status is ``ok``,
    ``undefined``, or ``failed``.
overlapping_identities:
    For each shared group, the source-profile id, partition identifiers, and
    the variants on each side.
partition_identifiers:
    Partition, development, and held-out ids that were examined.
independent_profile_counts:
    Overall and per-partition counts of authored source profiles, plus whether
    any examined partition can support an independent held-out comparison.
violations:
    Invariant breaks when status is ``failed``; otherwise empty.

Bounded example
---------------
::

    evaluate({
        "source_groups": [
            {"variant_id": "variant-a", "source_profile_id": "profile-a"},
            {"variant_id": "variant-a-para", "source_profile_id": "profile-a"},
            {"variant_id": "variant-b", "source_profile_id": "profile-b"},
        ],
        "partitions": [{
            "partition_id": "proposed-1",
            "development_id": "dev-1",
            "held_out_id": "hold-1",
            "development": ["variant-a"],
            "held_out": ["variant-a-para", "variant-b"],
        }],
    })

That call reports one shared source profile (``profile-a``) and two
independent profiles. It does not read a store.

Costly-operation guard
----------------------
``evaluate`` does not scan a corpus, open a database, call a model, embed
text, or write a file. It only counts groups in the records it was given.
Necessary references are the authored source-group records and the proposed
partition records. A missing reference stays a gap.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

CONCEPT_ID = "12"

PARAMETERS = {
    "concept_id": CONCEPT_ID,
    "grouping_unit": "authored_source_profile",
    "variant_rule": (
        "every variant stays associated with the authored source profile "
        "named in source_groups; variant ids are not parsed into profiles"
    ),
    "overlap_rule": (
        "a source-profile group is shared when at least one of its variants "
        "is in development and at least one is in held-out of the same "
        "proposed partition"
    ),
    "numerator": "distinct source-profile groups shared in at least one proposed partition",
    "denominator": "distinct authored source profiles represented in the examined partitions",
    "historical_partition": "not invented",
}

_CONTEXT_KEYS = (
    "snapshot_identity",
    "store_identity",
    "ranker_identity",
    "model_identity",
    "vector_identity",
    "ranking_inputs",
)


def evaluate(inputs):
    """Count source-profile groups shared by a proposed development/held-out split.

    See the module docstring for the input schema, output fields, and the
    costly-operation guard. This function does not invent a partition.
    """
    if not isinstance(inputs, Mapping):
        return _result(
            status="gap",
            gaps=[
                _gap(
                    "invalid_inputs",
                    "inputs must be a mapping of source-group and partition records.",
                    ["source_groups", "partitions"],
                )
            ],
        )

    context = _context(inputs)
    groups_available = _record_available(inputs, "source_groups")
    partitions_available = _record_available(inputs, "partitions")
    if not groups_available or not partitions_available:
        gaps = []
        if not groups_available:
            gaps.append(
                _gap(
                    "missing_source_groups",
                    "Source-group records are unavailable, so variants cannot be kept with their authored source profiles.",
                    ["source_groups"],
                )
            )
        if not partitions_available:
            gaps.append(
                _gap(
                    "missing_partitions",
                    "Proposed development and held-out partition records are unavailable. No historical partition was invented.",
                    ["partitions"],
                )
            )
        return _result(status="gap", gaps=gaps, provenance=_provenance(context, [], []))

    mapping, group_gaps, group_violations = _parse_source_groups(inputs.get("source_groups"))
    if group_violations:
        return _result(
            status="failed",
            provenance=_provenance(context, sorted(set(mapping)), []),
            violations=group_violations,
        )
    if group_gaps:
        return _result(
            status="gap",
            gaps=group_gaps,
            provenance=_provenance(context, sorted(set(mapping.values())), []),
        )

    partitions, partition_gaps, partition_violations = _parse_partitions(inputs.get("partitions"))
    if partition_violations:
        return _result(
            status="failed",
            provenance=_provenance(context, sorted(set(mapping.values())), []),
            violations=partition_violations,
        )
    if partition_gaps:
        return _result(
            status="gap",
            gaps=partition_gaps,
            provenance=_provenance(
                context,
                sorted(set(mapping.values())),
                _partition_identifiers(partitions),
            ),
        )

    unmapped = _unmapped_variants(mapping, partitions)
    if unmapped:
        return _result(
            status="gap",
            gaps=[
                _gap(
                    "missing_variant_mapping",
                    "Partition membership includes variants with no authored source-profile mapping.",
                    ["source_groups"],
                    variant_ids=unmapped,
                )
            ],
            provenance=_provenance(
                context,
                sorted(set(mapping.values())),
                _partition_identifiers(partitions),
            ),
        )

    return _score(mapping, partitions, context)


def _score(mapping, partitions, context):
    overlapping = []
    per_partition = []
    represented = set()
    usable = False

    for partition in partitions:
        development_profiles = _profiles_for(mapping, partition["development"])
        held_out_profiles = _profiles_for(mapping, partition["held_out"])
        shared = development_profiles & held_out_profiles
        union = development_profiles | held_out_profiles
        represented |= union
        exclusive_development = development_profiles - held_out_profiles
        exclusive_held_out = held_out_profiles - development_profiles
        partition_usable = bool(exclusive_development) and bool(exclusive_held_out)
        usable = usable or partition_usable
        per_partition.append(
            {
                "partition_id": partition["partition_id"],
                "development_id": partition["development_id"],
                "held_out_id": partition["held_out_id"],
                "development_profile_count": len(development_profiles),
                "held_out_profile_count": len(held_out_profiles),
                "independent_profile_count": len(union),
                "overlapping_profile_count": len(shared),
                "overlapping_source_profile_ids": sorted(shared),
                "held_out_comparison_supported": partition_usable,
            }
        )
        for source_profile_id in sorted(shared):
            overlapping.append(
                {
                    "source_profile_id": source_profile_id,
                    "partition_id": partition["partition_id"],
                    "development_id": partition["development_id"],
                    "held_out_id": partition["held_out_id"],
                    "development_variants": _variants_on_side(
                        mapping, partition["development"], source_profile_id
                    ),
                    "held_out_variants": _variants_on_side(
                        mapping, partition["held_out"], source_profile_id
                    ),
                }
            )

    denominator = len(represented)
    identifiers = _partition_identifiers(partitions)
    counts = {
        "overall": denominator,
        "in_source_groups": len(set(mapping.values())),
        "overlapping": len({row["source_profile_id"] for row in overlapping}),
        "held_out_comparison_supported": usable,
        "by_partition": per_partition,
    }
    provenance = _provenance(context, sorted(set(mapping.values())), identifiers)
    if denominator == 0:
        return _result(
            status="undefined",
            metric=_metric(0, 0),
            provenance=provenance,
            overlapping_identities=[],
            partition_identifiers=identifiers,
            independent_profile_counts=counts,
        )

    numerator = counts["overlapping"]
    return _result(
        status="ok",
        metric=_metric(numerator, denominator, held_out_comparison_supported=usable),
        provenance=provenance,
        overlapping_identities=overlapping,
        partition_identifiers=identifiers,
        independent_profile_counts=counts,
    )


def _record_available(inputs, key):
    if key not in inputs:
        return False
    value = inputs.get(key)
    if value is None:
        return False
    return True


def _parse_source_groups(raw):
    mapping = {}
    gaps = []
    violations = []
    if isinstance(raw, Mapping):
        records = [
            {"variant_id": variant_id, "source_profile_id": source_profile_id}
            for variant_id, source_profile_id in raw.items()
        ]
    elif isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        records = list(raw)
    else:
        return {}, [
            _gap(
                "invalid_source_groups",
                "Source-group records must be a list of associations or a variant-to-profile mapping.",
                ["source_groups"],
            )
        ], []

    for record in records:
        if isinstance(record, Mapping) and "variant_ids" in record:
            source_profile_id = _identifier(record, "source_profile_id", "profile_id")
            variant_ids = record.get("variant_ids")
            if source_profile_id is None or not isinstance(variant_ids, Sequence) or isinstance(
                variant_ids, (str, bytes)
            ):
                gaps.append(
                    _gap(
                        "invalid_source_groups",
                        "A source-group record is missing an authored source profile or its variant list.",
                        ["source_groups"],
                    )
                )
                continue
            pairs = [(variant_id, source_profile_id) for variant_id in variant_ids]
        elif isinstance(record, Mapping):
            pairs = [
                (
                    _identifier(record, "variant_id", "case_id"),
                    _identifier(record, "source_profile_id", "profile_id"),
                )
            ]
        else:
            gaps.append(
                _gap(
                    "invalid_source_groups",
                    "A source-group record is not a mapping.",
                    ["source_groups"],
                )
            )
            continue
        for variant_id, source_profile_id in pairs:
            if not isinstance(variant_id, str) or not variant_id.strip():
                gaps.append(
                    _gap(
                        "invalid_source_groups",
                        "A source-group record is missing a variant id.",
                        ["source_groups"],
                    )
                )
                continue
            if not isinstance(source_profile_id, str) or not source_profile_id.strip():
                gaps.append(
                    _gap(
                        "invalid_source_groups",
                        "A source-group record is missing an authored source profile id.",
                        ["source_groups"],
                    )
                )
                continue
            variant_id = variant_id.strip()
            source_profile_id = source_profile_id.strip()
            previous = mapping.get(variant_id)
            if previous is not None and previous != source_profile_id:
                violations.append(
                    {
                        "code": "conflicting_source_profile",
                        "detail": "A variant is associated with more than one authored source profile.",
                        "variant_id": variant_id,
                        "source_profile_ids": sorted({previous, source_profile_id}),
                    }
                )
                continue
            mapping[variant_id] = source_profile_id
    if violations:
        return mapping, [], violations
    return mapping, gaps, []


def _parse_partitions(raw):
    if isinstance(raw, Mapping):
        raw_partitions = [raw]
    elif isinstance(raw, Sequence) and not isinstance(raw, (str, bytes)):
        raw_partitions = list(raw)
    else:
        return [], [
            _gap(
                "invalid_partitions",
                "Partition records must name development and held-out membership. No historical partition was invented.",
                ["partitions"],
            )
        ], []

    partitions = []
    gaps = []
    violations = []
    for record in raw_partitions:
        if not isinstance(record, Mapping):
            gaps.append(
                _gap(
                    "invalid_partitions",
                    "A partition record is not a mapping. No historical partition was invented.",
                    ["partitions"],
                )
            )
            continue
        partition_id = _identifier(record, "partition_id", "id")
        development_id = _identifier(record, "development_id", "development_partition_id")
        held_out_id = _identifier(record, "held_out_id", "held_out_partition_id")
        development = _membership(record, "development", "development_variants", "development_cases")
        held_out = _membership(record, "held_out", "held_out_variants", "held_out_cases")
        if (
            partition_id is None
            or development_id is None
            or held_out_id is None
            or development is None
            or held_out is None
        ):
            gaps.append(
                _gap(
                    "incomplete_partition",
                    "A proposed partition is missing its identifier or a development or held-out membership list. No historical partition was invented.",
                    ["partitions"],
                )
            )
            continue
        if development_id == held_out_id:
            violations.append(
                {
                    "code": "indistinct_partition_sides",
                    "detail": "Development and held-out partition identifiers are not distinct.",
                    "partition_id": partition_id,
                    "development_id": development_id,
                    "held_out_id": held_out_id,
                }
            )
            continue
        development_ids, development_error = _variant_ids(development)
        held_out_ids, held_out_error = _variant_ids(held_out)
        if development_error or held_out_error:
            gaps.append(
                _gap(
                    "invalid_partition_membership",
                    "Partition membership must be a list of variant ids.",
                    ["partitions"],
                    partition_id=partition_id,
                )
            )
            continue
        both = sorted(set(development_ids) & set(held_out_ids))
        if both:
            violations.append(
                {
                    "code": "variant_on_both_sides",
                    "detail": "A variant is listed in both the development and held-out sides of one proposed partition.",
                    "partition_id": partition_id,
                    "development_id": development_id,
                    "held_out_id": held_out_id,
                    "variant_ids": both,
                }
            )
            continue
        partitions.append(
            {
                "partition_id": partition_id,
                "development_id": development_id,
                "held_out_id": held_out_id,
                "development": development_ids,
                "held_out": held_out_ids,
            }
        )
    if violations:
        return [], gaps, violations
    return partitions, gaps, []


def _membership(record, *keys):
    for key in keys:
        if key in record:
            return record.get(key)
    return None


def _variant_ids(values):
    if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
        return [], True
    cleaned = []
    for value in values:
        if not isinstance(value, str) or not value.strip():
            return [], True
        cleaned.append(value.strip())
    return cleaned, False


def _identifier(record, *keys):
    for key in keys:
        if key not in record:
            continue
        value = record.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
        return None
    return None


def _unmapped_variants(mapping, partitions):
    missing = []
    for partition in partitions:
        for variant_id in partition["development"] + partition["held_out"]:
            if variant_id not in mapping:
                missing.append(variant_id)
    return sorted(set(missing))


def _profiles_for(mapping, variant_ids):
    return {mapping[variant_id] for variant_id in variant_ids}


def _variants_on_side(mapping, variant_ids, source_profile_id):
    return sorted(
        variant_id
        for variant_id in variant_ids
        if mapping.get(variant_id) == source_profile_id
    )


def _partition_identifiers(partitions):
    return [
        {
            "partition_id": partition["partition_id"],
            "development_id": partition["development_id"],
            "held_out_id": partition["held_out_id"],
        }
        for partition in partitions
    ]


def _context(inputs):
    nested = inputs.get("context")
    if not isinstance(nested, Mapping):
        nested = {}
    found = {}
    for key in _CONTEXT_KEYS:
        if key in inputs:
            found[key] = inputs.get(key)
        elif key in nested:
            found[key] = nested.get(key)
        else:
            found[key] = None
    return found


def _provenance(context, source_profile_ids, partition_identifiers):
    provenance = {
        "concept_id": CONCEPT_ID,
        "source_profile_ids": list(source_profile_ids),
        "partition_identifiers": partition_identifiers,
        "historical_partition_invented": False,
    }
    provenance.update(context)
    return provenance


def _metric(numerator, denominator, held_out_comparison_supported=None):
    value = None
    if denominator:
        value = numerator / denominator
    return {
        "name": "shared_source_profile_groups",
        "numerator": numerator,
        "denominator": denominator,
        "value": value,
        "unit": "source_profile_groups",
        "held_out_comparison_supported": held_out_comparison_supported,
    }


def _gap(code, detail, inputs_needed, **extra):
    gap = {
        "code": code,
        "detail": detail,
        "inputs_needed": list(inputs_needed),
    }
    gap.update(extra)
    return gap


def _result(
    status,
    gaps=None,
    metric=None,
    provenance=None,
    overlapping_identities=None,
    partition_identifiers=None,
    independent_profile_counts=None,
    violations=None,
):
    if metric is None:
        metric = {
            "name": "shared_source_profile_groups",
            "numerator": None,
            "denominator": None,
            "value": None,
            "unit": "source_profile_groups",
            "held_out_comparison_supported": None,
        }
    if provenance is None:
        provenance = _provenance(_context({}), [], [])
    if independent_profile_counts is None:
        independent_profile_counts = {
            "overall": None,
            "in_source_groups": None,
            "overlapping": None,
            "held_out_comparison_supported": None,
            "by_partition": [],
        }
    return {
        "concept_id": CONCEPT_ID,
        "status": status,
        "metric": metric,
        "parameters": dict(PARAMETERS),
        "provenance": provenance,
        "gaps": list(gaps or []),
        "overlapping_identities": list(overlapping_identities or []),
        "partition_identifiers": list(
            partition_identifiers if partition_identifiers is not None else provenance.get("partition_identifiers") or []
        ),
        "independent_profile_counts": independent_profile_counts,
        "violations": list(violations or []),
    }
