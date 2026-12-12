"""Ant Design UI components with graceful fallbacks.

Uses streamlit-antd-components when available, falling back to native
Streamlit + markdown so the app keeps working without the package.

All functions accept the same core props regardless of backend.
"""

from __future__ import annotations

import hashlib
import html
from typing import Optional

try:
    import streamlit_antd_components as sac
    HAS_SAC = True
except ImportError:  # pragma: no cover
    HAS_SAC = False


# ---------------------------------------------------------------------------
# Card
# ---------------------------------------------------------------------------
def card(
    *,
    title: Optional[str] = None,
    description: Optional[str] = None,
    image: Optional[str] = None,
    href: Optional[str] = None,
    color: str = "primary",
    size: str = "md",
) -> None:
    """Render a card. Falls back to a styled markdown container."""
    # styled container
    import streamlit as st

    title_html = f"<h4>{title}</h4>" if title else ""
    desc_html = f"<p>{description}</p>" if description else ""
    st.markdown(
        f"""
        <div style="
            border:1px solid var(--cth-border);
            border-radius:12px;
            padding:1rem;
            background:var(--cth-card);
            margin-bottom:1rem;
        ">
            {title_html}
            {desc_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Badge / label
# ---------------------------------------------------------------------------
def badge(
    label: str,
    *,
    color: str = "primary",
    size: str = "sm",
) -> None:
    """Render a pill-shaped badge. Falls back to a styled span."""
    import streamlit as st

    color_map = {
        "primary": "var(--cth-primary)",
        "success": "var(--cth-success)",
        "warning": "var(--cth-warning)",
        "danger": "var(--cth-danger)",
        "muted": "var(--cth-muted)",
    }
    bg = color_map.get(color, "var(--cth-primary)")
    text = "white" if color in ("primary", "success", "danger") else "var(--cth-text)"
    st.markdown(
        f"""
        <span style="
            display:inline-flex;
            align-items:center;
            gap:0.4rem;
            padding:0.35rem 0.9rem;
            border-radius:999px;
            font-size:0.75rem;
            font-weight:700;
            background:{bg};
            color:{text};
            border:none;
        ">{label}</span>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Button
# ---------------------------------------------------------------------------
def button(
    label: str,
    *,
    href: Optional[str] = None,
    target: Optional[str] = None,
    icon: Optional[str] = None,
    color: str = "primary",
    size: str = "md",
    disabled: bool = False,
    use_container_width: bool = False,
    key: Optional[str] = None,
) -> bool:
    """Render a button. Returns True when clicked."""
    import streamlit as st

    return st.button(
        label,
        key=key,
        use_container_width=use_container_width,
        disabled=disabled,
    )


# ---------------------------------------------------------------------------
# Divider
# ---------------------------------------------------------------------------
def divider(
    *,
    label: Optional[str] = None,
    align: str = "center",
    color: str = "default",
) -> None:
    """Render a section divider."""
    if HAS_SAC:
        sac.divider(label=label, align=align, color=color)
        return

    import streamlit as st

    st.divider()


# ---------------------------------------------------------------------------
# Alert
# ---------------------------------------------------------------------------
def alert(
    label: str,
    *,
    description: Optional[str] = None,
    color: str = "info",
    icon: bool = True,
    closable: bool = False,
) -> None:
    """Render an alert / callout box."""
    if HAS_SAC:
        sac.alert(
            label=label,
            description=description,
            color=color,
            icon=icon,
            closable=closable,
        )
        return

    import streamlit as st

    color_map = {
        "success": "success",
        "info": "info",
        "warning": "warning",
        "error": "error",
        "danger": "error",
    }
    st_type = color_map.get(color, "info")
    if description:
        getattr(st, st_type)(f"**{label}** — {description}", icon="ℹ️" if icon else None)
    else:
        getattr(st, st_type)(label, icon="ℹ️" if icon else None)


# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
def tabs(
    items: list[str],
    *,
    index: int = 0,
    keys: Optional[list[str]] = None,
) -> int:
    """Render tab navigation. Returns the active tab index."""
    if HAS_SAC:
        return sac.tabs(
            items=list(items),
            index=index,
            keys=keys or [f"tab_{i}" for i in range(len(items))],
        )

    import streamlit as st

    return st.tabs(list(items))[0] if False else st.radio(
        "Tabs",
        options=list(range(len(items))),
        format_func=lambda i: items[i],
        index=index,
        horizontal=True,
        label_visibility="collapsed",
    )


# ---------------------------------------------------------------------------
# Menu
# ---------------------------------------------------------------------------
def menu(
    items: list[dict],
    *,
    index: int = 0,
    format_func=None,
    size: str = "md",
    color: str = "primary",
) -> str:
    """Render a vertical navigation menu. Returns the selected key."""
    if HAS_SAC:
        return sac.menu(
            items=items,
            index=index,
            format_func=format_func,
            size=size,
            color=color,
        )

    import streamlit as st

    labels = [it.get("label", it.get("key", "")) for it in items]
    keys = [it.get("key", str(i)) for i, it in enumerate(items)]
    choice = st.radio(
        "Navigation",
        options=list(range(len(items))),
        format_func=lambda i: labels[i],
        index=index,
        label_visibility="collapsed",
    )
    return keys[choice]


# ---------------------------------------------------------------------------
# Stat badge (custom composite: value + label)
# ---------------------------------------------------------------------------
def stat_card(
    *,
    value: str,
    label: str,
    color: str = "primary",
) -> None:
    """Render a stat card: big value, small label."""
    import streamlit as st

    st.markdown(
        f"""
        <div style="
            border:1px solid var(--cth-border);
            border-radius:12px;
            padding:1rem;
            background:var(--cth-card);
            text-align:center;
            margin-bottom:1rem;
        ">
            <div style="font-size:1.75rem;font-weight:800;color:var(--cth-primary);">{value}</div>
            <div style="font-size:0.75rem;color:var(--cth-muted);text-transform:uppercase;letter-spacing:0.08em;margin-top:0.25rem;">{label}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Helper: criterion badge with status color
# ---------------------------------------------------------------------------
# Page handoff when `text` is not the unsliced saved criterion. Existing
# positional callers stay valid; this keyword is how the page passes the
# complete original wording beside the 60-character flag.
FULL_SAVED_TEXT_ARGUMENT = "full_saved_text"
CRITERION_PREVIEW_CHARS = 60

_CRITERION_STATUS_COLOR = {
    "met": "success",
    "not_met": "danger",
    "uncertian": "warning",
    "uncertain": "warning",
}
_CRITERION_STATUS_ICON = {
    "met": "✅",
    "not_met": "❌",
    "uncertian": "⚠️",
    "uncertain": "⚠️",
}


def _criterion_flag_label(status: str) -> str:
    icon = _CRITERION_STATUS_ICON.get(status, "")
    if icon:
        return f"{icon} {status.replace('_', ' ').title()}"
    return status


def _criterion_identity(
    status: str,
    saved: str,
    trial_id: Optional[str],
    criterion_id: Optional[str],
) -> str:
    """Identity is the trial, the criterion, and the full wording — not the preview."""
    trial = "" if trial_id is None else str(trial_id)
    named = "" if criterion_id is None else str(criterion_id)
    return "\x1f".join((trial, status, named, saved))


def criterion_badge_parts(
    status: str,
    text: str,
    *,
    full_saved_text: Optional[str] = None,
    trial_id: Optional[str] = None,
    criterion_id: Optional[str] = None,
) -> dict:
    """Pair the existing flag with the complete saved wording.

    The flag preview is ``text[:60]``, unchanged. ``full_saved_text`` is the
    selected trial's original criterion text. When the caller omits it, ``text``
    is used verbatim and is complete only if the caller did not pre-slice it.
    Qualifiers and exceptions are not rewritten or split.
    """
    preview = text[:CRITERION_PREVIEW_CHARS]
    saved = text if full_saved_text is None else full_saved_text
    flag_label = _criterion_flag_label(status)
    identity = _criterion_identity(status, saved, trial_id, criterion_id)
    return {
        "status": status,
        "flag_label": flag_label,
        "preview": preview,
        "badge_text": f"{flag_label}: {preview}",
        "color": _CRITERION_STATUS_COLOR.get(status, "primary"),
        "full_saved_text": saved,
        "flag_truncated": len(text) > CRITERION_PREVIEW_CHARS,
        "wording_hidden_by_flag": saved != preview,
        "trial_id": trial_id,
        "criterion_id": criterion_id,
        "identity": identity,
        "identity_token": hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16],
    }


def criterion_badge_html(parts: dict) -> str:
    """Flag pill and expandable saved wording on one row."""
    color_map = {
        "primary": "var(--cth-primary)",
        "success": "var(--cth-success)",
        "warning": "var(--cth-warning)",
        "danger": "var(--cth-danger)",
        "muted": "var(--cth-muted)",
    }
    color = parts["color"]
    background = color_map.get(color, "var(--cth-primary)")
    foreground = "white" if color in ("primary", "success", "danger") else "var(--cth-text)"
    flag = html.escape(parts["badge_text"], quote=True)
    saved = html.escape(parts["full_saved_text"], quote=True)
    status = html.escape(str(parts["status"]), quote=True)
    trial = html.escape("" if parts["trial_id"] is None else str(parts["trial_id"]), quote=True)
    token = html.escape(parts["identity_token"], quote=True)
    return (
        '<div class="cth-criterion-row" '
        f'data-criterion-identity="{token}" '
        f'data-flag-status="{status}" '
        f'data-trial-id="{trial}" '
        'style="display:flex;align-items:flex-start;gap:0.6rem;flex-wrap:wrap;margin-bottom:0.35rem;">'
        '<span style="display:inline-flex;align-items:center;gap:0.4rem;'
        "padding:0.35rem 0.9rem;border-radius:999px;font-size:0.75rem;font-weight:700;"
        f'background:{background};color:{foreground};border:none;">{flag}</span>'
        '<details class="cth-criterion-saved" style="flex:1;min-width:12rem;">'
        "<summary>Complete saved wording</summary>"
        '<p class="cth-criterion-saved-text" '
        f'style="white-space:pre-wrap;margin:0.35rem 0 0;">{saved}</p>'
        "</details></div>"
    )


def criterion_badge(
    status: str,
    text: str,
    *,
    full_saved_text: Optional[str] = None,
    trial_id: Optional[str] = None,
    criterion_id: Optional[str] = None,
) -> None:
    """Render a criterion flag and the complete saved wording beside it.

    ``criterion_badge(status, text)`` still works. The flag remains the status
    label plus a 60-character preview. Pass ``full_saved_text`` when ``text``
    is not the unsliced saved criterion. Pass ``trial_id`` and ``criterion_id``
    so a repeated short label does not keep the previous trial's wording.
    """
    import streamlit as st

    parts = criterion_badge_parts(
        status,
        text,
        full_saved_text=full_saved_text,
        trial_id=trial_id,
        criterion_id=criterion_id,
    )
    st.markdown(criterion_badge_html(parts), unsafe_allow_html=True)