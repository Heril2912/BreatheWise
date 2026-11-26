"""
Phase 8E.1: Durable travel classification, conservative shared-ride eligibility,
and fail-closed matching-consent rules.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum


class TravelRequirement(str, Enum):
    REQUIRED = "required"
    NOT_REQUIRED = "not_required"
    UNKNOWN = "unknown"


class TransportMode(str, Enum):
    CAR_DRIVER = "car_driver"
    CAR_PASSENGER = "car_passenger"
    RIDESHARE = "rideshare"
    PUBLIC_TRANSIT = "public_transit"
    WALK = "walk"
    BIKE = "bike"
    NONE = "none"
    UNKNOWN = "unknown"


class SharingConsentStatus(str, Enum):
    NOT_ASKED = "not_asked"
    GRANTED = "granted"
    DECLINED = "declined"
    REVOKED = "revoked"


class MatchingVisibilityLabel(str, Enum):
    SHAREABLE = "Shareable"
    UNSHAREABLE = "Unshareable"


_ELIGIBLE_MODES = {
    TransportMode.CAR_DRIVER,
    TransportMode.CAR_PASSENGER,
    TransportMode.RIDESHARE,
}


@dataclass(frozen=True)
class EligibilityResult:
    eligible: bool
    reason: str


def evaluate_shared_ride_eligibility(
    *,
    travel_requirement: TravelRequirement,
    transport_mode: TransportMode,
    has_destination: bool,
    has_schedule: bool,
) -> EligibilityResult:
    """
    Conservative, fail-closed shared-ride eligibility evaluation.
    Never infers eligibility from activity-title keywords alone.
    """
    if travel_requirement == TravelRequirement.NOT_REQUIRED:
        return EligibilityResult(eligible=False, reason="no_travel_required")
    if travel_requirement == TravelRequirement.UNKNOWN:
        return EligibilityResult(eligible=False, reason="travel_requirement_unknown")
    if transport_mode not in _ELIGIBLE_MODES:
        return EligibilityResult(eligible=False, reason="unsupported_transport_mode")
    if not has_destination or not has_schedule:
        return EligibilityResult(eligible=False, reason="missing_destination_or_schedule")
    return EligibilityResult(eligible=True, reason="eligible_supported_vehicle_trip")


def compute_material_trip_hash(
    *,
    household_id: uuid.UUID,
    subject_type: str,
    origin: str | None,
    destination: str | None,
    scheduled_date: date | None,
    scheduled_start: datetime | None,
    transport_mode: TransportMode,
) -> str:
    """
    Computes a deterministic hash over material trip fields only.
    Unrelated title/notes edits do not alter this hash.
    """
    payload = {
        "household_id": str(household_id),
        "subject_type": subject_type,
        "origin": (origin or "").strip().lower(),
        "destination": (destination or "").strip().lower(),
        "scheduled_date": scheduled_date.isoformat() if scheduled_date else None,
        "scheduled_start": scheduled_start.isoformat() if scheduled_start else None,
        "transport_mode": transport_mode.value,
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def derive_matching_label(
    *,
    eligible: bool,
    consent_status: SharingConsentStatus,
    lifecycle_status: str,
    granted_material_hash: str | None,
    current_material_hash: str | None,
    actor_authorized: bool,
) -> MatchingVisibilityLabel:
    """
    Fail-closed server-side derivation of Shareable vs Unshareable.
    """
    if (
        eligible
        and consent_status == SharingConsentStatus.GRANTED
        and lifecycle_status == "planned"
        and granted_material_hash is not None
        and granted_material_hash == current_material_hash
        and actor_authorized
    ):
        return MatchingVisibilityLabel.SHAREABLE
    return MatchingVisibilityLabel.UNSHAREABLE
