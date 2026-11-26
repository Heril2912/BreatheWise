"""
Phase 8E.2: TravelConsentService for explicit sharing-consent lifecycle
and permission-scoped internal matching-candidate queries.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.modules.households.models import Membership
from app.modules.journeys.models import ActivityTravelConsent
from app.modules.journeys.travel_consent import (
    MatchingVisibilityLabel,
    SharingConsentStatus,
    TransportMode,
    TravelRequirement,
    compute_material_trip_hash,
    derive_matching_label,
    evaluate_shared_ride_eligibility,
)
from app.modules.planner.models import Activity

JOURNEY_MATCHING_PURPOSE = "household_journey_matching"


class TravelConsentAuthorizationError(PermissionError):
    """Raised when actor lacks household or subject authority for consent."""


@dataclass(frozen=True)
class MatchingCandidateRecord:
    activity_id: uuid.UUID
    household_id: uuid.UUID
    subject_type: str
    origin: str | None
    destination: str | None
    scheduled_date: object
    scheduled_start: object
    transport_mode: str
    granted_material_hash: str


class TravelConsentService:
    @staticmethod
    def _verify_actor_authority(
        db: Session, household_id: uuid.UUID, actor_id: uuid.UUID, subject_type: str
    ) -> Membership:
        mem = (
            db.query(Membership)
            .filter(
                Membership.household_id == household_id,
                Membership.user_id == actor_id,
                Membership.status == "active",
            )
            .first()
        )
        if mem is None:
            raise TravelConsentAuthorizationError("Actor is not an active household member.")
        if subject_type == "child" and mem.role not in ("admin", "guardian"):
            raise TravelConsentAuthorizationError(
                "Undefined or insufficient guardian authority for child journey consent."
            )
        return mem

    @classmethod
    def grant_consent(
        cls,
        db: Session,
        *,
        activity: Activity,
        consent_record: ActivityTravelConsent,
        actor_id: uuid.UUID,
        expected_material_hash: str,
    ) -> ActivityTravelConsent:
        cls._verify_actor_authority(db, activity.household_id, actor_id, activity.subject_type)

        req = TravelRequirement(consent_record.travel_requirement)
        mode = TransportMode(consent_record.transport_mode)
        elig = evaluate_shared_ride_eligibility(
            travel_requirement=req,
            transport_mode=mode,
            has_destination=bool(consent_record.destination),
            has_schedule=bool(activity.scheduled_date or activity.scheduled_start),
        )
        if not elig.eligible:
            raise ValueError(f"Trip is not eligible for sharing: {elig.reason}")

        current_hash = compute_material_trip_hash(
            household_id=activity.household_id,
            subject_type=activity.subject_type,
            origin=consent_record.origin,
            destination=consent_record.destination,
            scheduled_date=activity.scheduled_date,
            scheduled_start=activity.scheduled_start,
            transport_mode=mode,
        )
        if current_hash != expected_material_hash:
            raise ValueError("Material trip details changed; consent prompt is stale.")

        consent_record.consent_status = SharingConsentStatus.GRANTED.value
        consent_record.consent_actor_id = actor_id
        consent_record.consent_purpose = JOURNEY_MATCHING_PURPOSE
        consent_record.granted_material_hash = current_hash
        consent_record.consent_updated_at = datetime.now(UTC)
        db.flush()
        return consent_record

    @classmethod
    def decline_consent(
        cls,
        db: Session,
        *,
        activity: Activity,
        consent_record: ActivityTravelConsent,
        actor_id: uuid.UUID,
    ) -> ActivityTravelConsent:
        cls._verify_actor_authority(db, activity.household_id, actor_id, activity.subject_type)
        consent_record.consent_status = SharingConsentStatus.DECLINED.value
        consent_record.consent_actor_id = actor_id
        consent_record.consent_purpose = JOURNEY_MATCHING_PURPOSE
        consent_record.granted_material_hash = None
        consent_record.consent_updated_at = datetime.now(UTC)
        db.flush()
        return consent_record

    @classmethod
    def revoke_consent(
        cls,
        db: Session,
        *,
        activity: Activity,
        consent_record: ActivityTravelConsent,
        actor_id: uuid.UUID,
    ) -> ActivityTravelConsent:
        cls._verify_actor_authority(db, activity.household_id, actor_id, activity.subject_type)
        consent_record.consent_status = SharingConsentStatus.REVOKED.value
        consent_record.consent_actor_id = actor_id
        consent_record.consent_purpose = JOURNEY_MATCHING_PURPOSE
        consent_record.granted_material_hash = None
        consent_record.consent_updated_at = datetime.now(UTC)
        db.flush()
        return consent_record

    @staticmethod
    def invalidate_on_lifecycle_or_material_change(
        consent_record: ActivityTravelConsent,
    ) -> None:
        if consent_record.consent_status == SharingConsentStatus.GRANTED.value:
            consent_record.consent_status = SharingConsentStatus.REVOKED.value
            consent_record.granted_material_hash = None
            consent_record.consent_updated_at = datetime.now(UTC)

    @classmethod
    def query_matching_candidates(
        cls,
        db: Session,
        *,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        limit: int = 20,
    ) -> list[MatchingCandidateRecord]:
        """
        Internal permission-scoped query returning only active, eligible,
        currently consented journeys without exposing parent activity title/notes.
        """
        cls._verify_actor_authority(db, household_id, actor_id, "adult")
        bounded_limit = max(1, min(limit, 50))
        rows = (
            db.query(ActivityTravelConsent, Activity)
            .join(Activity, Activity.id == ActivityTravelConsent.activity_id)
            .filter(
                ActivityTravelConsent.household_id == household_id,
                ActivityTravelConsent.consent_status == SharingConsentStatus.GRANTED.value,
                ActivityTravelConsent.consent_purpose == JOURNEY_MATCHING_PURPOSE,
                Activity.status == "planned",
            )
            .limit(bounded_limit)
            .all()
        )
        results: list[MatchingCandidateRecord] = []
        for consent, act in rows:
            req = TravelRequirement(consent.travel_requirement)
            mode = TransportMode(consent.transport_mode)
            elig = evaluate_shared_ride_eligibility(
                travel_requirement=req,
                transport_mode=mode,
                has_destination=bool(consent.destination),
                has_schedule=bool(act.scheduled_date or act.scheduled_start),
            )
            current_hash = compute_material_trip_hash(
                household_id=act.household_id,
                subject_type=act.subject_type,
                origin=consent.origin,
                destination=consent.destination,
                scheduled_date=act.scheduled_date,
                scheduled_start=act.scheduled_start,
                transport_mode=mode,
            )
            label = derive_matching_label(
                eligible=elig.eligible,
                consent_status=SharingConsentStatus(consent.consent_status),
                lifecycle_status=act.status,
                granted_material_hash=consent.granted_material_hash,
                current_material_hash=current_hash,
                actor_authorized=True,
            )
            if label == MatchingVisibilityLabel.SHAREABLE:
                results.append(
                    MatchingCandidateRecord(
                        activity_id=act.id,
                        household_id=act.household_id,
                        subject_type=act.subject_type,
                        origin=consent.origin,
                        destination=consent.destination,
                        scheduled_date=act.scheduled_date,
                        scheduled_start=act.scheduled_start,
                        transport_mode=consent.transport_mode,
                        granted_material_hash=consent.granted_material_hash or "",
                    )
                )
        return results
