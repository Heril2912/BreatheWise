import uuid
from datetime import date

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.identity.router import get_current_user_and_session, verify_csrf
from app.modules.planner.schemas import (
    ActivityListQuery,
    ActivityListResponse,
    ActivityResponse,
    ActivityStatusEnum,
    ManualCreateActivityRequest,
    ManualUpdateActivityRequest,
    SubjectTypeEnum,
)
from app.modules.planner.service import ActivityService

router = APIRouter(prefix="/api/v1/households/{household_id}/activities", tags=["planner-activities"])


@router.post("", response_model=ActivityResponse, status_code=status.HTTP_201_CREATED)
def create_activity(
    household_id: uuid.UUID,
    req: ManualCreateActivityRequest,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> ActivityResponse:
    """Create an activity within the specified household."""
    user, _ = auth
    activity, is_replayed = ActivityService.create_activity(
        db=db,
        household_id=household_id,
        actor=user,
        req=req,
        idempotency_key=idempotency_key,
    )
    db.commit()
    db.refresh(activity)

    if is_replayed:
        response.status_code = status.HTTP_200_OK

    return ActivityResponse.model_validate(activity)


@router.get("", response_model=ActivityListResponse)
def list_activities(
    household_id: uuid.UUID,
    subject_type: SubjectTypeEnum | None = Query(None),
    subject_id: uuid.UUID | None = Query(None),
    activity_status: ActivityStatusEnum | None = Query(None, alias="status"),
    from_date: date | None = Query(None),
    to_date: date | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> ActivityListResponse:
    """List activities in household with filters and bounded pagination."""
    user, _ = auth
    query = ActivityListQuery(
        subject_type=subject_type,
        subject_id=subject_id,
        status=activity_status,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )
    activities, total_count = ActivityService.list_activities(
        db=db,
        household_id=household_id,
        actor_id=user.id,
        query=query,
    )
    return ActivityListResponse(
        activities=[ActivityResponse.model_validate(a) for a in activities],
        total_count=total_count,
        limit=limit,
        offset=offset,
    )


@router.get("/{activity_id}", response_model=ActivityResponse)
def get_activity(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> ActivityResponse:
    """Retrieve an activity by ID."""
    user, _ = auth
    activity = ActivityService.get_activity(
        db=db,
        household_id=household_id,
        actor_id=user.id,
        activity_id=activity_id,
    )
    return ActivityResponse.model_validate(activity)


@router.patch("/{activity_id}", response_model=ActivityResponse)
def update_activity(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    req: ManualUpdateActivityRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActivityResponse:
    """Update an activity with optimistic concurrency control."""
    user, _ = auth
    updated_activity = ActivityService.update_activity(
        db=db,
        household_id=household_id,
        actor=user,
        activity_id=activity_id,
        req=req,
    )
    db.commit()
    db.refresh(updated_activity)
    return ActivityResponse.model_validate(updated_activity)
