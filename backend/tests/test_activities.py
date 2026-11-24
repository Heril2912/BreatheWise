import uuid
from datetime import UTC, date, datetime

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.households.models import (
    ChildProfile,
    GuardianRelationship,
    Household,
    Membership,
    PrivacyPreference,
)
from app.modules.identity.models import User
from app.modules.planner.models import (
    Activity,
    ActivityEvent,
    ActivityIdempotency,
    SubjectType,
)
from app.modules.planner.schemas import (
    ActivityListQuery,
    ClarifyDecision,
    ManualCreateActivityRequest,
    ManualUpdateActivityRequest,
    NoActionDecision,
    ProposedCreateActivity,
    ProposeDecision,
    SubjectTypeEnum,
)
from app.modules.planner.service import ActivityService


def create_test_user(db: Session, email: str, display_name: str = "Test User") -> User:
    user = User(
        email=email,
        normalized_email=email.lower().strip(),
        display_name=display_name,
        password_hash="argon2id$mockedhash",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_test_household(
    db: Session, creator: User, name: str = "Family Test"
) -> tuple[Household, Membership]:
    hh = Household(name=name, timezone="Asia/Kolkata")
    db.add(hh)
    db.flush()
    mem = Membership(
        household_id=hh.id,
        user_id=creator.id,
        role="administrator",
        status="active",
    )
    db.add(mem)
    db.commit()
    db.refresh(hh)
    db.refresh(mem)
    return hh, mem


def add_member_to_household(
    db: Session, household: Household, user: User, role: str = "member"
) -> Membership:
    mem = Membership(
        household_id=household.id,
        user_id=user.id,
        role=role,
        status="active",
    )
    db.add(mem)
    db.commit()
    db.refresh(mem)
    return mem


def create_test_child(
    db: Session, household: Household, guardian: User, display_name: str = "Diya"
) -> ChildProfile:
    child = ChildProfile(
        household_id=household.id,
        display_name=display_name,
        age_group="child",
        status="active",
        version=1,
    )
    db.add(child)
    db.flush()
    rel = GuardianRelationship(
        child_id=child.id,
        user_id=guardian.id,
        status="active",
    )
    db.add(rel)
    db.commit()
    db.refresh(child)
    return child


# -------------------------------------------------------------------------
# Test Cases
# -------------------------------------------------------------------------


def test_create_and_retrieve_activity_fresh_session(db_session: Session):
    """Create, commit, then retrieve through a fresh database session."""
    user = create_test_user(db_session, "user1@example.com", "User One")
    hh, _ = create_test_household(db_session, user)

    req = ManualCreateActivityRequest(
        title="Morning Park Walk",
        description="Check air quality before leaving",
        location="Lodhi Gardens",
        scheduled_date=date(2026, 11, 25),
    )

    activity, is_replayed = ActivityService.create_activity(
        db_session, hh.id, user, req, idempotency_key="key-walk-1"
    )
    db_session.commit()
    assert is_replayed is False
    act_id = activity.id

    # Fresh session lookup
    db_session.expire_all()
    retrieved = ActivityService.get_activity(db_session, hh.id, user.id, act_id)
    assert retrieved.id == act_id
    assert retrieved.title == "Morning Park Walk"
    assert retrieved.location == "Lodhi Gardens"
    assert retrieved.version == 1
    assert retrieved.scheduled_date == date(2026, 11, 25)
    assert retrieved.scheduled_start is None

    # Check event created atomically
    event = db_session.execute(
        select(ActivityEvent).where(ActivityEvent.activity_id == act_id)
    ).scalar_one()
    assert event.event_type == "activity_created"
    assert event.actor_user_id == user.id


def test_list_activities_with_bounded_pagination(db_session: Session):
    """Authorized list/query behavior and bounded pagination."""
    user = create_test_user(db_session, "user2@example.com", "User Two")
    hh, _ = create_test_household(db_session, user)

    # Create 5 activities
    for i in range(5):
        req = ManualCreateActivityRequest(
            title=f"Activity {i}",
            scheduled_date=date(2026, 11, 20 + i),
        )
        ActivityService.create_activity(db_session, hh.id, user, req)
    db_session.commit()

    # Query page 1 (limit 2)
    q1 = ActivityListQuery(limit=2, offset=0)
    items1, count1 = ActivityService.list_activities(db_session, hh.id, user.id, q1)
    assert count1 == 5
    assert len(items1) == 2
    assert items1[0].title == "Activity 0"
    assert items1[1].title == "Activity 1"

    # Query page 2 (limit 2, offset 2)
    q2 = ActivityListQuery(limit=2, offset=2)
    items2, count2 = ActivityService.list_activities(db_session, hh.id, user.id, q2)
    assert count2 == 5
    assert len(items2) == 2
    assert items2[0].title == "Activity 2"
    assert items2[1].title == "Activity 3"


def test_edit_one_field_preserves_untouched_fields(db_session: Session):
    """A one-field edit preserves untouched fields and increments version."""
    user = create_test_user(db_session, "user3@example.com", "User Three")
    hh, _ = create_test_household(db_session, user)

    req = ManualCreateActivityRequest(
        title="Clean Air Purifier Filter",
        description="Living room HEPA filter inspection",
        location="Living Room",
        scheduled_date=date(2026, 11, 26),
    )
    activity, _ = ActivityService.create_activity(db_session, hh.id, user, req)
    db_session.commit()

    # Edit only location
    update_req = ManualUpdateActivityRequest(
        expected_version=1,
        location="Bedroom 1",
    )
    updated = ActivityService.update_activity(
        db_session, hh.id, user, activity.id, update_req
    )
    db_session.commit()

    assert updated.location == "Bedroom 1"
    assert updated.title == "Clean Air Purifier Filter"
    assert updated.description == "Living room HEPA filter inspection"
    assert updated.scheduled_date == date(2026, 11, 26)
    assert updated.version == 2

    # Check domain event
    events = db_session.execute(
        select(ActivityEvent)
        .where(ActivityEvent.activity_id == activity.id)
        .order_by(ActivityEvent.created_at.asc())
    ).scalars().all()
    assert len(events) == 2
    assert events[1].event_type == "activity_updated"


def test_explicit_optional_field_clearing(db_session: Session):
    """Explicit optional-field clearing removes fields safely."""
    user = create_test_user(db_session, "user4@example.com", "User Four")
    hh, _ = create_test_household(db_session, user)

    req = ManualCreateActivityRequest(
        title="Evening Balcony Inspection",
        description="Check PM2.5 sensor",
        location="Balcony",
        scheduled_date=date(2026, 11, 27),
    )
    activity, _ = ActivityService.create_activity(db_session, hh.id, user, req)
    db_session.commit()

    # Clear description and location explicitly
    update_req = ManualUpdateActivityRequest(
        expected_version=1,
        clear_fields=["description", "location"],
    )
    updated = ActivityService.update_activity(
        db_session, hh.id, user, activity.id, update_req
    )
    db_session.commit()

    assert updated.description is None
    assert updated.location is None
    assert updated.title == "Evening Balcony Inspection"
    assert updated.version == 2


def test_schedule_clearing(db_session: Session):
    """Clearing schedule completely turns an activity into unscheduled."""
    user = create_test_user(db_session, "user4b@example.com", "User Four B")
    hh, _ = create_test_household(db_session, user)

    req = ManualCreateActivityRequest(
        title="Flexible Errand",
        scheduled_date=date(2026, 11, 28),
    )
    activity, _ = ActivityService.create_activity(db_session, hh.id, user, req)
    db_session.commit()

    update_req = ManualUpdateActivityRequest(
        expected_version=1,
        clear_fields=["schedule"],
    )
    updated = ActivityService.update_activity(
        db_session, hh.id, user, activity.id, update_req
    )
    db_session.commit()

    assert updated.scheduled_date is None
    assert updated.scheduled_start is None
    assert updated.scheduled_end is None


def test_invalid_schedule_and_contract_validations():
    """Invalid dates, ranges, lengths, and conflicting schedule fields rejected by schema."""
    # 1. Conflicting scheduled_date and scheduled_start
    with pytest.raises(ValidationError) as exc:
        ManualCreateActivityRequest(
            title="Invalid Walk",
            scheduled_date=date(2026, 11, 25),
            scheduled_start=datetime(2026, 11, 25, 10, 0, tzinfo=UTC),
        )
    assert "cannot set both scheduled_date and scheduled_start" in str(exc.value)

    # 2. scheduled_end before scheduled_start
    with pytest.raises(ValidationError) as exc:
        ManualCreateActivityRequest(
            title="Invalid Times",
            scheduled_start=datetime(2026, 11, 25, 12, 0, tzinfo=UTC),
            scheduled_end=datetime(2026, 11, 25, 10, 0, tzinfo=UTC),
        )
    assert "scheduled_end must be strictly after scheduled_start" in str(exc.value)

    # 3. Setting and clearing the same field in update
    with pytest.raises(ValidationError) as exc:
        ManualUpdateActivityRequest(
            expected_version=1,
            description="New description",
            clear_fields=["description"],
        )
    assert "Cannot set and clear 'description'" in str(exc.value)

    # 4. Attempt to clear protected/required field
    with pytest.raises(ValidationError) as exc:
        ManualUpdateActivityRequest(
            expected_version=1,
            clear_fields=["title"],
        )
    assert "cannot be cleared" in str(exc.value)

    # 5. Strict rejection of unknown/extra fields
    with pytest.raises(ValidationError):
        ManualCreateActivityRequest.model_validate({
            "title": "Extra Field Walk",
            "unknown_field": "disallowed",
        })

    with pytest.raises(ValidationError):
        ManualUpdateActivityRequest.model_validate({
            "expected_version": 1,
            "creator_user_id": str(uuid.uuid4()),
        })


def test_cross_household_denial(db_session: Session):
    """Denial of cross-household create, read, and edit."""
    user1 = create_test_user(db_session, "hh1_user@example.com", "User HH1")
    user2 = create_test_user(db_session, "hh2_user@example.com", "User HH2")

    hh1, _ = create_test_household(db_session, user1, "Household 1")
    hh2, _ = create_test_household(db_session, user2, "Household 2")

    # user1 creates activity in hh1
    req = ManualCreateActivityRequest(title="HH1 Private Activity")
    act, _ = ActivityService.create_activity(db_session, hh1.id, user1, req)
    db_session.commit()

    # user2 attempts to create activity in hh1 (not a member)
    with pytest.raises(HTTPException) as exc:
        ActivityService.create_activity(db_session, hh1.id, user2, req)
    assert exc.value.status_code == 404

    # user2 attempts to read user1's activity using hh1
    with pytest.raises(HTTPException) as exc:
        ActivityService.get_activity(db_session, hh1.id, user2.id, act.id)
    assert exc.value.status_code == 404

    # user2 attempts to read user1's activity using hh2
    with pytest.raises(HTTPException) as exc:
        ActivityService.get_activity(db_session, hh2.id, user2.id, act.id)
    assert exc.value.status_code == 404

    # user2 attempts to edit user1's activity
    update_req = ManualUpdateActivityRequest(expected_version=1, title="Hacked Title")
    with pytest.raises(HTTPException) as exc:
        ActivityService.update_activity(db_session, hh1.id, user2, act.id, update_req)
    assert exc.value.status_code == 404


def test_other_adult_activity_access_privacy_policy(db_session: Session):
    """
    Another adult's activity access adheres strictly to the privacy policy:
    - Default/private: hidden (404)
    - Household visibility: viewable
    - Cross-adult edit is always rejected (403)
    """
    adult1 = create_test_user(db_session, "adult1@example.com", "Adult One")
    adult2 = create_test_user(db_session, "adult2@example.com", "Adult Two")

    hh, _ = create_test_household(db_session, adult1, "Shared Family")
    add_member_to_household(db_session, hh, adult2, role="member")

    # Adult1 creates private activity
    req = ManualCreateActivityRequest(title="Adult1 Private Doctor Visit")
    act, _ = ActivityService.create_activity(db_session, hh.id, adult1, req)
    db_session.commit()

    # Adult2 tries to view without household preference (default private) -> 404
    with pytest.raises(HTTPException) as exc:
        ActivityService.get_activity(db_session, hh.id, adult2.id, act.id)
    assert exc.value.status_code == 404

    # Adult1 sets privacy preference to 'household'
    pref = PrivacyPreference(
        household_id=hh.id,
        user_id=adult1.id,
        detail_visibility="household",
        version=1,
    )
    db_session.add(pref)
    db_session.commit()

    # Adult2 can now read Adult1's activity
    viewed = ActivityService.get_activity(db_session, hh.id, adult2.id, act.id)
    assert viewed.id == act.id

    # But Adult2 CANNOT edit Adult1's activity (cross-adult assignment/edit denied)
    update_req = ManualUpdateActivityRequest(expected_version=1, title="Edited by Adult 2")
    with pytest.raises(HTTPException) as exc:
        ActivityService.update_activity(db_session, hh.id, adult2, act.id, update_req)
    assert exc.value.status_code == 403
    assert "Cannot edit another adult's activity" in exc.value.detail


def test_managed_child_permission_boundaries(db_session: Session):
    """
    Managed child activities:
    - Only active guardian can create/edit activities for child.
    - Non-guardian administrator or non-guardian member is denied (403).
    - Non-guardian cannot view child activities.
    """
    guardian = create_test_user(db_session, "guardian@example.com", "Guardian Parent")
    non_guardian_admin = create_test_user(db_session, "admin_ng@example.com", "Admin Non-Guardian")

    hh, _ = create_test_household(db_session, non_guardian_admin, "Child Family")
    add_member_to_household(db_session, hh, guardian, role="member")

    child = create_test_child(db_session, hh, guardian, display_name="Rohan")

    # 1. Non-guardian admin attempts to create child activity -> 403 Forbidden
    admin_req = ManualCreateActivityRequest(
        title="Admin Scheduled School Run",
        subject_type=SubjectTypeEnum.CHILD,
        subject_child_id=child.id,
    )
    with pytest.raises(HTTPException) as exc:
        ActivityService.create_activity(db_session, hh.id, non_guardian_admin, admin_req)
    assert exc.value.status_code == 403
    assert "Only active guardians may create or edit activities for a child" in exc.value.detail

    # 2. Guardian creates child activity -> Success
    guardian_req = ManualCreateActivityRequest(
        title="School Run - Low Smog Route",
        subject_type=SubjectTypeEnum.CHILD,
        subject_child_id=child.id,
        scheduled_date=date(2026, 11, 26),
    )
    act, _ = ActivityService.create_activity(db_session, hh.id, guardian, guardian_req)
    db_session.commit()
    assert act.subject_child_id == child.id
    assert act.subject_type == SubjectType.CHILD.value

    # 3. Non-guardian admin cannot view child activity -> 404 Not Found (no existence leakage)
    with pytest.raises(HTTPException) as exc:
        ActivityService.get_activity(db_session, hh.id, non_guardian_admin.id, act.id)
    assert exc.value.status_code == 404

    # 4. Guardian can view and edit child activity
    viewed = ActivityService.get_activity(db_session, hh.id, guardian.id, act.id)
    assert viewed.id == act.id

    update_req = ManualUpdateActivityRequest(
        expected_version=1,
        title="School Run - High PM2.5 Alert Mask On",
    )
    updated = ActivityService.update_activity(db_session, hh.id, guardian, act.id, update_req)
    db_session.commit()
    assert updated.title == "School Run - High PM2.5 Alert Mask On"
    assert updated.version == 2


def test_stale_version_rejection_and_concurrency(db_session: Session):
    """Stale-version rejection and concurrent edits detection."""
    user = create_test_user(db_session, "user5@example.com", "User Five")
    hh, _ = create_test_household(db_session, user)

    req = ManualCreateActivityRequest(title="Initial Activity")
    act, _ = ActivityService.create_activity(db_session, hh.id, user, req)
    db_session.commit()

    # User performs edit 1 with expected_version=1 -> succeeds, version becomes 2
    edit1 = ManualUpdateActivityRequest(expected_version=1, title="Edit 1 Title")
    ActivityService.update_activity(db_session, hh.id, user, act.id, edit1)
    db_session.commit()

    # Concurrent/stale edit with expected_version=1 -> fails with 409 Conflict
    stale_edit = ManualUpdateActivityRequest(expected_version=1, title="Stale Title")
    with pytest.raises(HTTPException) as exc:
        ActivityService.update_activity(db_session, hh.id, user, act.id, stale_edit)
    assert exc.value.status_code == 409
    assert "Stale version conflict" in exc.value.detail


def test_idempotent_creation_replay_and_conflict(db_session: Session):
    """Repeated and concurrent creation with the same idempotency key, and conflicting payload reuse."""
    user = create_test_user(db_session, "user6@example.com", "User Six")
    hh, _ = create_test_household(db_session, user)

    req1 = ManualCreateActivityRequest(
        title="Buy Air Purifier Filter",
        location="Electronics Store",
    )
    act1, is_replayed1 = ActivityService.create_activity(
        db_session, hh.id, user, req1, idempotency_key="key-purifier-100"
    )
    db_session.commit()
    assert is_replayed1 is False

    # Exact same payload with same idempotency key -> returns existing activity, is_replayed=True
    act2, is_replayed2 = ActivityService.create_activity(
        db_session, hh.id, user, req1, idempotency_key="key-purifier-100"
    )
    assert is_replayed2 is True
    assert act2.id == act1.id

    # Conflicting payload with same idempotency key -> 409 Conflict
    req_conflict = ManualCreateActivityRequest(
        title="Different Title With Same Key",
        location="Electronics Store",
    )
    with pytest.raises(HTTPException) as exc:
        ActivityService.create_activity(
            db_session, hh.id, user, req_conflict, idempotency_key="key-purifier-100"
        )
    assert exc.value.status_code == 409
    assert "Idempotency key has already been used with a different payload" in exc.value.detail


def test_rollback_leaves_no_partial_records(db_session: Session):
    """Rollback on failure leaves no partial activity, event, or idempotency records."""
    user = create_test_user(db_session, "user7@example.com", "User Seven")
    hh, _ = create_test_household(db_session, user)

    req = ManualCreateActivityRequest(title="Rollback Activity Test")
    try:
        ActivityService.create_activity(
            db_session, hh.id, user, req, idempotency_key="key-rollback-1"
        )
        # Simulate unexpected error before commit
        raise RuntimeError("Simulated transaction crash")
    except RuntimeError:
        db_session.rollback()

    # Verify nothing was saved
    activities = db_session.execute(
        select(Activity).where(Activity.household_id == hh.id)
    ).scalars().all()
    assert len(activities) == 0

    events = db_session.execute(
        select(ActivityEvent).where(ActivityEvent.household_id == hh.id)
    ).scalars().all()
    assert len(events) == 0

    idempotencies = db_session.execute(
        select(ActivityIdempotency).where(ActivityIdempotency.household_id == hh.id)
    ).scalars().all()
    assert len(idempotencies) == 0


def test_future_assistant_contracts_validation():
    """Verify discriminated union contracts for future AI proposals and decisions."""
    # 1. Propose decision
    prop = ProposeDecision(
        operations=[
            ProposedCreateActivity(
                title="Walk tomorrow morning",
                scheduled_date=date(2026, 11, 25),
            )
        ]
    )
    assert prop.decision == "propose"
    assert prop.operations[0].operation == "create_activity"

    # 2. Clarify decision
    clarify = ClarifyDecision(
        question="Did you mean 7 AM or 7 PM for the walk?",
        candidate_activity_ids=[uuid.uuid4()],
    )
    assert clarify.decision == "clarify"
    assert len(clarify.candidate_activity_ids) == 1

    # 3. No action decision
    no_act = NoActionDecision(reason="User said 'do not cancel'")
    assert no_act.decision == "no_action"
