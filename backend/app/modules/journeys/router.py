"""
Authenticated travel-consent endpoints (Phase 8F.1).
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.identity.router import get_current_user_and_session, verify_csrf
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
    derive_matching_label,
    evaluate_shared_ride_eligibility,
)
from app.modules.planner.models import Activity

router = APIRouter(
    prefix="/api/v1/households/{household_id}/activities/{activity_id}/travel-consent",
    tags=["journeys"],
)


class GrantTravelConsentPayload(BaseModel):
    expected_material_hash: str


class TravelConsentStateOut(BaseModel):
    activity_id: uuid.UUID
    travel_requirement: str
    transport_mode: str
    eligible: bool
    eligibility_reason: str
    consent_status: str
    matching_label: str
    current_material_hash: str


def _build_state_out(act: Activity, consent: ActivityTravelConsent) -> TravelConsentStateOut:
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
    return TravelConsentStateOut(
        activity_id=act.id,
        travel_requirement=consent.travel_requirement,
        transport_mode=consent.transport_mode,
        eligible=elig.eligible,
        eligibility_reason=elig.reason,
        consent_status=consent.consent_status,
        matching_label=label.value,
        current_material_hash=current_hash,
    )


def _load_activity_and_consent(
    db: Session, household_id: uuid.UUID, activity_id: uuid.UUID
) -> tuple[Activity, ActivityTravelConsent]:
    act = (
        db.query(Activity)
        .filter(Activity.id == activity_id, Activity.household_id == household_id)
        .first()
    )
    if act is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity not found.")
    consent = (
        db.query(ActivityTravelConsent)
        .filter(ActivityTravelConsent.activity_id == activity_id)
        .first()
    )
    if consent is None:
        consent = ActivityTravelConsent(activity_id=act.id, household_id=act.household_id)
        db.add(consent)
        db.flush()
    return act, consent


@router.get("", response_model=TravelConsentStateOut)
def get_travel_consent(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> TravelConsentStateOut:
    actor, _ = auth
    try:
        act, consent = _load_activity_and_consent(db, household_id, activity_id)
        TravelConsentService._verify_actor_authority(db, household_id, actor.id, act.subject_type)
    except TravelConsentAuthorizationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    return _build_state_out(act, consent)


@router.post("/grant", response_model=TravelConsentStateOut)
def grant_travel_consent(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    payload: GrantTravelConsentPayload,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> TravelConsentStateOut:
    actor, _ = auth
    act, consent = _load_activity_and_consent(db, household_id, activity_id)
    try:
        TravelConsentService.grant_consent(
            db,
            activity=act,
            consent_record=consent,
            actor_id=actor.id,
            expected_material_hash=payload.expected_material_hash,
        )
        db.commit()
    except TravelConsentAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    return _build_state_out(act, consent)


@router.post("/decline", response_model=TravelConsentStateOut)
def decline_travel_consent(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> TravelConsentStateOut:
    actor, _ = auth
    act, consent = _load_activity_and_consent(db, household_id, activity_id)
    try:
        TravelConsentService.decline_consent(
            db, activity=act, consent_record=consent, actor_id=actor.id
        )
        db.commit()
    except TravelConsentAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    return _build_state_out(act, consent)


@router.post("/revoke", response_model=TravelConsentStateOut)
def revoke_travel_consent(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> TravelConsentStateOut:
    actor, _ = auth
    act, consent = _load_activity_and_consent(db, household_id, activity_id)
    try:
        TravelConsentService.revoke_consent(
            db, activity=act, consent_record=consent, actor_id=actor.id
        )
        db.commit()
    except TravelConsentAuthorizationError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    return _build_state_out(act, consent)
