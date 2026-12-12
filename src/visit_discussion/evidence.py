"""Select whole registry criteria locally, without making a second model request."""

import re

_HEADING = re.compile(r"^(?:key )?(?:inclusion|exclusion) criteria\b", re.I)
_BULLET = re.compile(r"^(?:\d+[.)]|[-*•])\s+")
_STOP = set((
    "a i of is it in to an on my be do me about after and are can criteria does for how "
    "may meaning mean the this trial study what when where which with"
).split())
_BUDGET = 3200


def _terms(text):
    return set(re.findall(r"[a-z0-9]+", text.casefold())) - _STOP


def _passages(text):
    """Keep continuations, nested bullets and exceptions with their parent rule."""
    heading = ""
    current = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        is_heading = _HEADING.match(line)
        if is_heading or (_BULLET.match(raw) and current):
            if current:
                yield heading + " ".join(current)
                current = []
            if is_heading:
                heading = is_heading.group() + ": "
                line = line[is_heading.end():].lstrip(": ")
                if not line:
                    continue
        current.append(line)
    if current:
        yield heading + " ".join(current)


def eligibility_excerpt(text, question, criteria):
    """Keep small records intact. Prefer question hits, then existing matched statements."""
    if len(text) <= _BUDGET:
        return text
    query = _terms(question)
    ranked = []
    for index, block in enumerate(_passages(text)):
        hits = len(_terms(block) & query)
        matched = any(item in block for item in criteria if item)
        if hits or matched:
            ranked.append((-hits, not matched, index, block))
    selected = []
    remaining = _BUDGET
    for _, _, index, block in sorted(ranked):
        if len(block) <= remaining:
            selected.append((index, block))
            remaining -= len(block) + 1
    return "\n".join(block for _, block in sorted(selected))
