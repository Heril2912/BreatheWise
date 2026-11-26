"""
Focused tests for Phase 8E.2: TravelConsentService lifecycle & authorization.
"""

from __future__ import annotations

import uuid
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.modules.journeys.models import ActivityTravelConsent
from app.modules.journeys.service import (
    TravelConsentAuthorizationError,
    TravelConsentService,
)
from app.modules.journeys.travel_consent import (
    SharingConsentStatus,
    TransportMode,
    TravelRequirement,
    compute_material_trip_hash,
)


def test_grant_rejects_unauthorized_or_child_without_guardian():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None

    act = SimpleNamespace(
        id=uuid.uuid4(),
        household_id=uuid.uuid4(),
        subject_type="adult",
        scheduled_date=date(2026, 11, 27),
        scheduled_start=None,
    )
    consent = ActivityTravelConsent(
        activity_id=act.id,
        household_id=act.household_id,
        travel_requirement=TravelRequirement.REQUIRED.value,
        transport_mode=TransportMode.CAR_DRIVER.value,
        destination="Office",
    )

    with pytest.raises(TravelConsentAuthorizationError):
        TravelConsentService.grant_consent(
            db,
            activity=act,
            consent_record=consent,
            actor_id=uuid.uuid4(),
            expected_material_hash="abc",
        )


def test_grant_and_invalidate_lifecycle():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = SimpleNamespace(role="admin")

    hh_id = uuid.uuid4()
    act = SimpleNamespace(
        id=uuid.uuid4(),
        household_id=hh_id,
        subject_type="adult",
        scheduled_date=date(2026, 11, 27),
        scheduled_start=None,
    )
    consent = ActivityTravelConsent(
        activity_id=act.id,
        household_id=hh_id,
        travel_requirement=TravelRequirement.REQUIRED.value,
        transport_mode=TransportMode.CAR_DRIVER.value,
        origin="Home",
        destination="Office",
    )
    mat_hash = compute_material_trip_hash(
        household_id=hh_id,
        subject_type="adult",
        origin="Home",
        destination="Office",
        scheduled_date=date(2026, 11, 27),
        scheduled_start=None,
        transport_mode=TransportMode.CAR_DRIVER,
    )

    updated = TravelConsentService.grant_consent(
        db,
        activity=act,
        consent_record=consent,
        actor_id=uuid.uuid4(),
        expected_material_hash=mat_hash,
    )
    assert updated.consent_status == SharingConsentStatus.GRANTED.value
    assert updated.granted_material_hash == mat_hash

    TravelConsentService.invalidate_on_lifecycle_or_material_change(updated)
    assert updated.consent_status == SharingConsentStatus.REVOKED.value
    assert updated.granted_material_hash is None
