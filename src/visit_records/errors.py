"""Errors for the owned patient-record store."""

from __future__ import annotations


class AccessDenied(PermissionError):
    """The session may not read or change this record."""


class RevisionConflict(Exception):
    """A save named a revision that is no longer current."""

    def __init__(self, patient_id: str, provided: int, current: int):
        self.patient_id = patient_id
        self.provided = provided
        self.current = current
        super().__init__(
            f"revision conflict for {patient_id}: provided {provided}, current {current}"
        )


class RecordNotFound(LookupError):
    """The owned record or attachment is not in the patient store."""


class InvalidAttachment(ValueError):
    """An upload failed the type, size, or name check."""


class InvalidRecord(ValueError):
    """Editable fields were missing, unknown, or the wrong type."""
