import uuid
from datetime import date

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.identity.models import Session as DbSession
from app.modules.identity.models import User
from app.modules.identity.router import get_current_user_and_session, verify_csrf
from app.modules.planner.progress_service import ProgressService
from app.modules.planner.schemas import (
    ActivityCompleteRequest,
    ActivityListQuery,
    ActivityListResponse,
    ActivityPermanentDeleteRequest,
    ActivityPermanentDeleteResponse,
    ActivityReopenRequest,
    ActivityResponse,
    ActivityStatusEnum,
    ManualCreateActivityRequest,
    ManualUpdateActivityRequest,
    ProgressCorrectionRequest,
    ProgressListResponse,
    ProgressReportRequest,
    ProgressReportResponse,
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
    include_archived: bool = Query(False, description="Include unexpired completed activities in archive view"),
    from_date: date | None = Query(None),
    to_date: date | None = Query(None),
    q: str | None = Query(None, max_length=200),
    unscheduled_only: bool = Query(False),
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
        include_archived=include_archived,
        from_date=from_date,
        to_date=to_date,
        q=q,
        unscheduled_only=unscheduled_only,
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


@router.post("/permanent-delete", response_model=ActivityPermanentDeleteResponse)
def permanent_delete_activities(
    household_id: uuid.UUID,
    req: ActivityPermanentDeleteRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActivityPermanentDeleteResponse:
    """Permanently delete a bounded batch of activities from the database."""
    user, _ = auth
    result = ActivityService.permanent_delete_activities(
        db=db,
        household_id=household_id,
        actor=user,
        req=req,
    )
    db.commit()
    return result


# -------------------------------------------------------------------------
# Phase 3C.1 Progress Reports & Lifecycle Endpoints
# -------------------------------------------------------------------------


@router.post(
    "/{activity_id}/progress",
    response_model=ProgressReportResponse,
    status_code=status.HTTP_201_CREATED,
)
def report_activity_progress(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    req: ProgressReportRequest,
    response: Response,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> ProgressReportResponse:
    """Record self-reported progress for an activity."""
    user, _ = auth
    report, is_replayed = ProgressService.report_progress(
        db=db,
        household_id=household_id,
        activity_id=activity_id,
        actor=user,
        req=req,
        idempotency_key=idempotency_key,
    )
    db.commit()
    db.refresh(report)

    if is_replayed:
        response.status_code = status.HTTP_200_OK

    return ProgressReportResponse.model_validate(report)


@router.get(
    "/{activity_id}/progress",
    response_model=ProgressListResponse,
    status_code=status.HTTP_200_OK,
)
def get_activity_progress_history(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    db: Session = Depends(get_db),
) -> ProgressListResponse:
    """Retrieve progress history and computed active aggregate summary."""
    user, _ = auth
    return ProgressService.get_progress_history_and_summary(
        db=db,
        household_id=household_id,
        activity_id=activity_id,
        actor_id=user.id,
        limit=limit,
        offset=offset,
    )


@router.patch(
    "/{activity_id}/progress/{report_id}",
    response_model=ProgressReportResponse,
    status_code=status.HTTP_200_OK,
)
def correct_activity_progress(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    report_id: uuid.UUID,
    req: ProgressCorrectionRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ProgressReportResponse:
    """Correct a specific progress report with optimistic concurrency protection."""
    user, _ = auth
    corrected_report = ProgressService.correct_progress(
        db=db,
        household_id=household_id,
        activity_id=activity_id,
        report_id=report_id,
        actor=user,
        req=req,
    )
    db.commit()
    db.refresh(corrected_report)
    return ProgressReportResponse.model_validate(corrected_report)


@router.post(
    "/{activity_id}/complete",
    response_model=ActivityResponse,
    status_code=status.HTTP_200_OK,
)
def complete_activity(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    req: ActivityCompleteRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActivityResponse:
    """Explicitly complete an activity and establish purge eligibility."""
    user, _ = auth
    completed = ProgressService.complete_activity(
        db=db,
        household_id=household_id,
        activity_id=activity_id,
        actor=user,
        req=req,
    )
    db.commit()
    db.refresh(completed)
    return ActivityResponse.model_validate(completed)


@router.post(
    "/{activity_id}/reopen",
    response_model=ActivityResponse,
    status_code=status.HTTP_200_OK,
)
def reopen_activity(
    household_id: uuid.UUID,
    activity_id: uuid.UUID,
    req: ActivityReopenRequest,
    auth: tuple[User, DbSession] = Depends(get_current_user_and_session),
    _: None = Depends(verify_csrf),
    db: Session = Depends(get_db),
) -> ActivityResponse:
    """Reopen a completed activity before purge eligibility."""
    user, _ = auth
    reopened = ProgressService.reopen_activity(
        db=db,
        household_id=household_id,
        activity_id=activity_id,
        actor=user,
        req=req,
    )
    db.commit()
    db.refresh(reopened)
    return ActivityResponse.model_validate(reopened)
