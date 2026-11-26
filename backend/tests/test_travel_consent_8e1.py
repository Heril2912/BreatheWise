"""
Focused tests for Phase 8E.1: Travel classification, eligibility, and fail-closed consent rules.
"""

from __future__ import annotations

import uuid
from datetime import date

import pytest

from app.modules.journeys.travel_consent import (
    MatchingVisibilityLabel,
    SharingConsentStatus,
    TransportMode,
    TravelRequirement,
    compute_material_trip_hash,
    derive_matching_label,
    evaluate_shared_ride_eligibility,
)


@pytest.mark.parametrize(
    "req,mode,has_dest,has_sched,expected_eligible,expected_reason",
    [
        (TravelRequirement.NOT_REQUIRED, TransportMode.NONE, False, True, False, "no_travel_required"),
        (TravelRequirement.UNKNOWN, TransportMode.UNKNOWN, True, True, False, "travel_requirement_unknown"),
        (TravelRequirement.REQUIRED, TransportMode.WALK, True, True, False, "unsupported_transport_mode"),
        (TravelRequirement.REQUIRED, TransportMode.CAR_DRIVER, False, True, False, "missing_destination_or_schedule"),
        (TravelRequirement.REQUIRED, TransportMode.CAR_DRIVER, True, True, True, "eligible_supported_vehicle_trip"),
    ],
)
def test_eligibility_rules(req, mode, has_dest, has_sched, expected_eligible, expected_reason):
    res = evaluate_shared_ride_eligibility(
        travel_requirement=req,
        transport_mode=mode,
        has_destination=has_dest,
        has_schedule=has_sched,
    )
    assert res.eligible is expected_eligible
    assert res.reason == expected_reason


def test_fail_closed_matching_label_and_material_hash():
    hh_id = uuid.uuid4()
    h1 = compute_material_trip_hash(
        household_id=hh_id,
        subject_type="adult",
        origin="Home",
        destination="Office",
        scheduled_date=date(2026, 11, 27),
        scheduled_start=None,
        transport_mode=TransportMode.CAR_DRIVER,
    )
    h2 = compute_material_trip_hash(
        household_id=hh_id,
        subject_type="adult",
        origin="Home",
        destination="Gym",
        scheduled_date=date(2026, 11, 27),
        scheduled_start=None,
        transport_mode=TransportMode.CAR_DRIVER,
    )
    assert h1 != h2

    # Valid grant + matching hash + planned + authorized -> Shareable
    assert (
        derive_matching_label(
            eligible=True,
            consent_status=SharingConsentStatus.GRANTED,
            lifecycle_status="planned",
            granted_material_hash=h1,
            current_material_hash=h1,
            actor_authorized=True,
        )
        == MatchingVisibilityLabel.SHAREABLE
    )

    # Material change -> Unshareable
    assert (
        derive_matching_label(
            eligible=True,
            consent_status=SharingConsentStatus.GRANTED,
            lifecycle_status="planned",
            granted_material_hash=h1,
            current_material_hash=h2,
            actor_authorized=True,
        )
        == MatchingVisibilityLabel.UNSHAREABLE
    )

    # Revoked or cancelled or unauthorized -> Unshareable
    assert (
        derive_matching_label(
            eligible=True,
            consent_status=SharingConsentStatus.REVOKED,
            lifecycle_status="planned",
            granted_material_hash=h1,
            current_material_hash=h1,
            actor_authorized=True,
        )
        == MatchingVisibilityLabel.UNSHAREABLE
    )
    assert (
        derive_matching_label(
            eligible=True,
            consent_status=SharingConsentStatus.GRANTED,
            lifecycle_status="cancelled",
            granted_material_hash=h1,
            current_material_hash=h1,
            actor_authorized=True,
        )
        == MatchingVisibilityLabel.UNSHAREABLE
    )
    assert (
        derive_matching_label(
            eligible=True,
            consent_status=SharingConsentStatus.GRANTED,
            lifecycle_status="planned",
            granted_material_hash=h1,
            current_material_hash=h1,
            actor_authorized=False,
        )
        == MatchingVisibilityLabel.UNSHAREABLE
    )
