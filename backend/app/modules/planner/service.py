import hashlib
import json
import uuid
from datetime import UTC, datetime, time, timedelta
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.modules.households.models import (
    ChildProfile,
    GuardianRelationship,
    Membership,
    PrivacyPreference,
)
from app.modules.identity.models import User
from app.modules.planner.models import (
    Activity,
    ActivityEvent,
    ActivityIdempotency,
    ActivityStatus,
    SubjectType,
)
from app.modules.planner.schemas import (
    ActivityListQuery,
    ActivityPermanentDeleteRequest,
    ActivityPermanentDeleteResponse,
    ManualCreateActivityRequest,
    ManualUpdateActivityRequest,
    SubjectTypeEnum,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


def ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def resolve_household_datetime(
    db: Session, household_id: uuid.UUID, dt: datetime | None
) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(UTC)
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    from app.modules.households.models import Household

    tz_name = db.execute(
        select(Household.timezone).where(Household.id == household_id)
    ).scalar_one_or_none()
    try:
        tz = ZoneInfo(tz_name or "UTC")
    except ZoneInfoNotFoundError:
        tz = UTC
    return dt.replace(tzinfo=tz).astimezone(UTC)


class ActivityService:
    @classmethod
    def verify_active_membership(
        cls, db: Session, household_id: uuid.UUID, user_id: uuid.UUID
    ) -> Membership:
        """Verify the actor has an active membership in the target household."""
        membership = db.execute(
            select(Membership).where(
                Membership.household_id == household_id,
                Membership.user_id == user_id,
                Membership.status == "active",
            )
        ).scalar_one_or_none()
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Household not found or access denied.",
            )
        return membership

    @classmethod
    def verify_subject_write_permission(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        subject_type: SubjectTypeEnum,
        subject_child_id: uuid.UUID | None,
    ) -> tuple[uuid.UUID | None, uuid.UUID | None]:
        """
        Verify write permission for the activity subject:
        - Adult subject: actor can only create/edit activities for themselves.
          (Cross-adult assignment without implemented delegation is strictly rejected).
        - Child subject: actor MUST have an active GuardianRelationship for the child in the household.
          (Administrators without guardianship are denied; non-guardians are denied).
        Returns (subject_user_id, subject_child_id).
        """
        if subject_type == SubjectTypeEnum.ADULT:
            return actor_id, None

        if subject_type == SubjectTypeEnum.CHILD:
            if not subject_child_id:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Child ID is required for child activities.",
                )
            # Verify child belongs to household and is active
            child = db.execute(
                select(ChildProfile).where(
                    ChildProfile.id == subject_child_id,
                    ChildProfile.household_id == household_id,
                    ChildProfile.status == "active",
                )
            ).scalar_one_or_none()
            if not child:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Child profile not found or access denied.",
                )

            # Check explicit guardianship
            guardian_rel = db.execute(
                select(GuardianRelationship).where(
                    GuardianRelationship.child_id == subject_child_id,
                    GuardianRelationship.user_id == actor_id,
                    GuardianRelationship.status == "active",
                )
            ).scalar_one_or_none()
            if not guardian_rel:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only active guardians may create or edit activities for a child.",
                )

            return None, subject_child_id

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported subject type: {subject_type}",
        )

    @classmethod
    def can_view_activity(
        cls, db: Session, activity: Activity, actor_id: uuid.UUID
    ) -> bool:
        """
        Read permission check:
        - If actor is the creator or the adult subject: allowed.
        - If subject is a child: allowed ONLY if actor is an active guardian of that child.
        - If subject is another adult:
          Check target adult's PrivacyPreference in this household:
            * 'household': all active members in the household can view.
            * 'selected_adults': actor_id must be in target adult's selected_adult_ids.
            * 'private' (or default): strictly forbidden to other adults.
        """
        if activity.creator_user_id == actor_id or activity.subject_user_id == actor_id:
            return True

        if activity.subject_type == SubjectType.CHILD.value and activity.subject_child_id:
            guardian = db.execute(
                select(GuardianRelationship).where(
                    GuardianRelationship.child_id == activity.subject_child_id,
                    GuardianRelationship.user_id == actor_id,
                    GuardianRelationship.status == "active",
                )
            ).scalar_one_or_none()
            return guardian is not None

        if activity.subject_type == SubjectType.ADULT.value and activity.subject_user_id:
            pref = db.execute(
                select(PrivacyPreference).where(
                    PrivacyPreference.household_id == activity.household_id,
                    PrivacyPreference.user_id == activity.subject_user_id,
                )
            ).scalar_one_or_none()
            if not pref:
                return False
            if pref.detail_visibility == "household":
                return True
            if pref.detail_visibility == "selected_adults":
                try:
                    selected_ids = json.loads(pref.selected_adult_ids)
                    return str(actor_id) in selected_ids
                except (ValueError, TypeError):
                    return False
            return False

        return False

    @classmethod
    def create_activity(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        req: ManualCreateActivityRequest,
        idempotency_key: str | None = None,
    ) -> tuple[Activity, bool]:
        """
        Creates an activity atomically.
        Enforces membership, subject permissions, replay protection via idempotency,
        and saves an 'activity_created' ActivityEvent in the same transaction.
        Returns (activity, is_replayed).
        """
        cls.verify_active_membership(db, household_id, actor.id)
        subject_user_id, subject_child_id = cls.verify_subject_write_permission(
            db, household_id, actor.id, req.subject_type, req.subject_child_id
        )

        # Idempotency check if key provided
        clean_key = idempotency_key.strip() if idempotency_key else None
        if clean_key:
            payload_dict = {
                "title": req.title,
                "description": req.description,
                "location": req.location,
                "subject_type": req.subject_type.value,
                "subject_child_id": str(req.subject_child_id) if req.subject_child_id else None,
                "scheduled_date": req.scheduled_date.isoformat() if req.scheduled_date else None,
                "scheduled_start": req.scheduled_start.isoformat() if req.scheduled_start else None,
                "scheduled_end": req.scheduled_end.isoformat() if req.scheduled_end else None,
            }
            payload_bytes = json.dumps(payload_dict, sort_keys=True).encode("utf-8")
            payload_hash = hashlib.sha256(payload_bytes).hexdigest()

            existing_idem = db.execute(
                select(ActivityIdempotency).where(
                    ActivityIdempotency.household_id == household_id,
                    ActivityIdempotency.actor_user_id == actor.id,
                    ActivityIdempotency.operation == "create_activity",
                    ActivityIdempotency.idempotency_key == clean_key,
                )
            ).scalar_one_or_none()

            if existing_idem:
                if existing_idem.payload_hash != payload_hash:
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail="Idempotency key has already been used with a different payload.",
                    )
                # Replay existing committed activity
                existing_activity = db.execute(
                    select(Activity).where(Activity.id == existing_idem.activity_id)
                ).scalar_one_or_none()
                if existing_activity:
                    # If existing activity is expired/purge-eligible, report that the resource has expired
                    pe = ensure_utc(existing_activity.purge_eligible_at)
                    if pe and pe <= utc_now():
                        raise HTTPException(
                            status_code=status.HTTP_410_GONE,
                            detail="Operation was previously applied, but the resulting activity was purged under retention policy.",
                        )
                    return existing_activity, True
                else:
                    # Tombstone: record exists in idempotency table, but activity was physically purged
                    raise HTTPException(
                        status_code=status.HTTP_410_GONE,
                        detail="Operation was previously applied, but the resulting activity was purged under retention policy.",
                    )

        activity = Activity(
            household_id=household_id,
            creator_user_id=actor.id,
            subject_type=req.subject_type.value,
            subject_user_id=subject_user_id,
            subject_child_id=subject_child_id,
            title=req.title,
            description=req.description,
            location=req.location,
            status=ActivityStatus.PLANNED.value,
            scheduled_date=req.scheduled_date,
            scheduled_start=resolve_household_datetime(db, household_id, req.scheduled_start),
            scheduled_end=resolve_household_datetime(db, household_id, req.scheduled_end),
            version=1,
        )
        db.add(activity)
        db.flush()  # assign activity.id

        event_payload = json.dumps({
            "title": activity.title,
            "status": activity.status,
            "scheduled_date": activity.scheduled_date.isoformat() if activity.scheduled_date else None,
            "scheduled_start": activity.scheduled_start.isoformat() if activity.scheduled_start else None,
            "scheduled_end": activity.scheduled_end.isoformat() if activity.scheduled_end else None,
        })
        event = ActivityEvent(
            activity_id=activity.id,
            household_id=household_id,
            actor_user_id=actor.id,
            event_type="activity_created",
            payload=event_payload,
        )
        db.add(event)

        if clean_key:
            idem_record = ActivityIdempotency(
                household_id=household_id,
                actor_user_id=actor.id,
                operation="create_activity",
                idempotency_key=clean_key,
                payload_hash=payload_hash,
                activity_id=activity.id,
            )
            db.add(idem_record)

        db.flush()
        return activity, False

    @classmethod
    def get_activity(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        activity_id: uuid.UUID,
    ) -> Activity:
        """
        Retrieves a single activity if permitted.
        Prevents existence disclosure for unauthorized activities (returns 404).
        """
        cls.verify_active_membership(db, household_id, actor_id)

        activity = db.execute(
            select(Activity).where(
                Activity.id == activity_id,
                Activity.household_id == household_id,
            )
        ).scalar_one_or_none()

        if not activity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        # Immediate Expiry Exclusion: Purge-eligible activities cannot be retrieved in ordinary flows
        pe = ensure_utc(activity.purge_eligible_at)
        if pe and pe <= utc_now():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        if not cls.can_view_activity(db, activity, actor_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        return activity

    @classmethod
    def list_activities(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor_id: uuid.UUID,
        query: ActivityListQuery,
    ) -> tuple[list[Activity], int]:
        """
        Queries permitted activities for the actor with bounded pagination.
        Filters scope in SQL as much as possible, applying visibility boundaries.
        """
        cls.verify_active_membership(db, household_id, actor_id)
        now_utc = utc_now()

        # Base query scoped to household
        stmt = select(Activity).where(Activity.household_id == household_id)

        # Immediate Expiry Exclusion: Purge-eligible records are ALWAYS excluded from product visibility
        stmt = stmt.where(
            (Activity.purge_eligible_at.is_(None)) | (Activity.purge_eligible_at > now_utc)
        )

        # Archive Visibility: If status not explicitly requested, exclude completed unless include_archived is True
        if query.status is not None:
            stmt = stmt.where(Activity.status == query.status.value)
        elif not query.include_archived:
            stmt = stmt.where(
                Activity.status.notin_(
                    [ActivityStatus.COMPLETED.value, ActivityStatus.CANCELLED.value]
                )
            )

        if query.q and query.q.strip():
            stmt = stmt.where(Activity.title.ilike(f"%{query.q.strip()}%"))

        if query.unscheduled_only:
            stmt = stmt.where(
                Activity.scheduled_date.is_(None),
                Activity.scheduled_start.is_(None),
            )

        if query.subject_type is not None:
            stmt = stmt.where(Activity.subject_type == query.subject_type.value)
            if query.subject_id is not None:
                if query.subject_type == SubjectTypeEnum.ADULT:
                    stmt = stmt.where(Activity.subject_user_id == query.subject_id)
                else:
                    stmt = stmt.where(Activity.subject_child_id == query.subject_id)

        if query.from_date is not None or query.to_date is not None:
            from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
            from app.modules.households.models import Household

            tz_name = db.execute(
                select(Household.timezone).where(Household.id == household_id)
            ).scalar_one_or_none()
            try:
                household_tz = ZoneInfo(tz_name or "UTC")
            except ZoneInfoNotFoundError:
                household_tz = UTC

            if query.from_date is not None:
                from_utc = datetime.combine(query.from_date, time.min, tzinfo=household_tz).astimezone(UTC)
                stmt = stmt.where(
                    (Activity.scheduled_date >= query.from_date)
                    | (Activity.scheduled_start >= from_utc)
                )
            if query.to_date is not None:
                to_utc_exclusive = datetime.combine(
                    query.to_date + timedelta(days=1), time.min, tzinfo=household_tz
                ).astimezone(UTC)
                stmt = stmt.where(
                    (Activity.scheduled_date <= query.to_date)
                    | (Activity.scheduled_start < to_utc_exclusive)
                )

        stmt = stmt.order_by(
            Activity.scheduled_date.asc().nulls_last(),
            Activity.scheduled_start.asc().nulls_last(),
            Activity.created_at.desc(),
        )

        candidates = db.execute(stmt).scalars().all()

        # Filter by visibility permission
        permitted = [a for a in candidates if cls.can_view_activity(db, a, actor_id)]
        total_count = len(permitted)

        paginated = permitted[query.offset : query.offset + query.limit]
        return paginated, total_count

    @classmethod
    def update_activity(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        activity_id: uuid.UUID,
        req: ManualUpdateActivityRequest,
    ) -> Activity:
        """
        Edits an activity with optimistic concurrency control.
        - Verifies membership and write permissions.
        - Enforces expected_version matches current version; raises 409 Conflict if stale.
        - Whitelists editable fields.
        - Emits activity_updated domain event.
        - Advances version monotonically.
        """
        cls.verify_active_membership(db, household_id, actor.id)

        activity = db.execute(
            select(Activity).where(
                Activity.id == activity_id,
                Activity.household_id == household_id,
            )
        ).scalar_one_or_none()

        if not activity:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        # Immediate Expiry Exclusion
        pe = ensure_utc(activity.purge_eligible_at)
        if pe and pe <= utc_now():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Activity not found or access denied.",
            )

        # Write permission check on the existing activity's subject
        if activity.subject_type == SubjectType.ADULT.value:
            if activity.subject_user_id != actor.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot edit another adult's activity.",
                )
        elif activity.subject_type == SubjectType.CHILD.value:
            guardian = db.execute(
                select(GuardianRelationship).where(
                    GuardianRelationship.child_id == activity.subject_child_id,
                    GuardianRelationship.user_id == actor.id,
                    GuardianRelationship.status == "active",
                )
            ).scalar_one_or_none()
            if not guardian:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only active guardians may edit a child's activity.",
                )

        # Optimistic concurrency check
        if activity.version != req.expected_version:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Stale version conflict. Target record is version {activity.version}, but request expected {req.expected_version}.",
            )

        changed_fields: dict[str, Any] = {}

        # 1. Update text fields if provided
        if req.title is not None and req.title != activity.title:
            changed_fields["title"] = {"old": activity.title, "new": req.title}
            activity.title = req.title

        if req.description is not None and req.description != activity.description:
            changed_fields["description"] = {"old": activity.description, "new": req.description}
            activity.description = req.description

        if req.location is not None and req.location != activity.location:
            changed_fields["location"] = {"old": activity.location, "new": req.location}
            activity.location = req.location

        if req.status is not None and req.status.value != activity.status:
            changed_fields["status"] = {"old": activity.status, "new": req.status.value}
            activity.status = req.status.value

        # 2. Update schedule fields
        # Check if clearing schedule
        if "schedule" in req.clear_fields:
            if activity.scheduled_date is not None or activity.scheduled_start is not None or activity.scheduled_end is not None:
                changed_fields["schedule"] = "cleared"
                activity.scheduled_date = None
                activity.scheduled_start = None
                activity.scheduled_end = None
        else:
            # Handle explicit clearing of individual fields
            if "description" in req.clear_fields and activity.description is not None:
                changed_fields["description"] = {"old": activity.description, "new": None}
                activity.description = None
            if "location" in req.clear_fields and activity.location is not None:
                changed_fields["location"] = {"old": activity.location, "new": None}
                activity.location = None
            if "scheduled_date" in req.clear_fields and activity.scheduled_date is not None:
                changed_fields["scheduled_date"] = {"old": activity.scheduled_date.isoformat(), "new": None}
                activity.scheduled_date = None
            if "scheduled_start" in req.clear_fields and activity.scheduled_start is not None:
                changed_fields["scheduled_start"] = {"old": activity.scheduled_start.isoformat(), "new": None}
                activity.scheduled_start = None
            if "scheduled_end" in req.clear_fields and activity.scheduled_end is not None:
                changed_fields["scheduled_end"] = {"old": activity.scheduled_end.isoformat(), "new": None}
                activity.scheduled_end = None

            # Handle explicit new values
            if req.scheduled_date is not None:
                changed_fields["scheduled_date"] = {"old": activity.scheduled_date.isoformat() if activity.scheduled_date else None, "new": req.scheduled_date.isoformat()}
                activity.scheduled_date = req.scheduled_date
                # If setting date, clear start and end if not cleared already
                activity.scheduled_start = None
                activity.scheduled_end = None

            if req.scheduled_start is not None:
                old_start = activity.scheduled_start
                new_start = resolve_household_datetime(db, household_id, req.scheduled_start)
                changed_fields["scheduled_start"] = {"old": old_start.isoformat() if old_start else None, "new": new_start.isoformat()}
                activity.scheduled_start = new_start
                activity.scheduled_date = None
                if (
                    req.scheduled_end is None
                    and "scheduled_end" not in req.clear_fields
                    and activity.scheduled_end is not None
                    and old_start is not None
                ):
                    activity.scheduled_end = new_start + (activity.scheduled_end - old_start)

            if req.scheduled_end is not None:
                new_end = resolve_household_datetime(db, household_id, req.scheduled_end)
                changed_fields["scheduled_end"] = {"old": activity.scheduled_end.isoformat() if activity.scheduled_end else None, "new": new_end.isoformat()}
                activity.scheduled_end = new_end

        # Post-update schedule validity check
        if activity.scheduled_date is not None and (activity.scheduled_start is not None or activity.scheduled_end is not None):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Conflicting schedule fields after update.",
            )
        if activity.scheduled_end is not None and activity.scheduled_start is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="scheduled_end requires scheduled_start to be set.",
            )
        if (
            activity.scheduled_start is not None
            and activity.scheduled_end is not None
            and activity.scheduled_end <= activity.scheduled_start
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="scheduled_end must be strictly after scheduled_start.",
            )

        # Increment version
        activity.version += 1
        activity.updated_at = utc_now()

        event = ActivityEvent(
            activity_id=activity.id,
            household_id=household_id,
            actor_user_id=actor.id,
            event_type="activity_updated",
            payload=json.dumps(changed_fields),
        )
        db.add(event)
        db.flush()

        return activity

    @classmethod
    def permanent_delete_activities(
        cls,
        db: Session,
        household_id: uuid.UUID,
        actor: User,
        req: ActivityPermanentDeleteRequest,
    ) -> ActivityPermanentDeleteResponse:
        """
        Permanently delete a bounded batch of activities and their owned dependents
        in a single all-or-none transaction.
        """
        cls.verify_active_membership(db, household_id, actor.id)

        target_ids = [item.activity_id for item in req.items]
        expected_versions = {item.activity_id: item.expected_version for item in req.items}

        activities = (
            db.execute(
                select(Activity).where(
                    Activity.household_id == household_id,
                    Activity.id.in_(target_ids),
                )
            )
            .scalars()
            .all()
        )
        by_id = {act.id: act for act in activities}

        if len(by_id) != len(target_ids):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more requested activities were not found.",
            )

        for act_id in target_ids:
            act = by_id[act_id]
            if act.subject_type == SubjectType.ADULT.value and act.subject_user_id != actor.id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Cannot permanently delete another adult's activity.",
                )
            cls.verify_subject_write_permission(
                db=db,
                household_id=household_id,
                actor_id=actor.id,
                subject_type=SubjectTypeEnum(act.subject_type),
                subject_child_id=act.subject_child_id,
            )
            if act.version != expected_versions[act_id]:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Version conflict on one or more selected activities. Please refresh and try again.",
                )

        # Physically delete the activity rows; owned dependents (ActivityEvent,
        # ActivityProgressReport, ActivityFocus) cascade via ON DELETE CASCADE,
        # while proposal/clarification/idempotency references become NULL via ON DELETE SET NULL.
        db.execute(
            delete(Activity).where(
                Activity.household_id == household_id,
                Activity.id.in_(target_ids),
            )
        )
        db.flush()

        return ActivityPermanentDeleteResponse(
            deleted_ids=target_ids,
            deleted_count=len(target_ids),
        )
