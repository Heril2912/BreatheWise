# BreatheWise Manual Activity HTTP API Documentation
**Feature**: F01 Family Day Planner & Voice Phase 2A  
**Version**: Phase 2A.2 Manual Activity API  
**Base URL**: `/api/v1/households/{household_id}/activities`

---

## 1. Overview and Security Conventions

The Activity HTTP API enables authenticated household members to create, view, list, and patch activity records. It operates purely as deterministic backend functionality without any dependency on AI or external inference runtimes.

### Security & Context Requirements
- **Authentication**: Requires a valid session token via the `bw_session` HttpOnly cookie or an `Authorization: Bearer <session_token>` header.
- **CSRF Protection**: All mutating methods (`POST`, `PATCH`) require the double-submit CSRF cookie (`bw_csrf`) matched by the `X-CSRF-Token` HTTP header.
- **Origin Validation**: Rejects requests from untrusted origins with `403 Forbidden`. Permitted origins are configured via `FRONTEND_ORIGIN` (default `http://localhost:5173`).
- **Household Scoping**: Every route requires the URL path parameter `household_id`. The authenticated actor must have an active membership in that household. Non-members receive `404 Not Found` (preventing household existence disclosure).
- **Timeouts**: Client calls should use the default 15-second timeout (`DEFAULT_TIMEOUT_MS = 15000`) and standard cancellation via `AbortController`.

---

## 2. Endpoints Reference

### 2.1 Create Activity
`POST /api/v1/households/{household_id}/activities`

Creates an activity atomically and emits an `activity_created` domain event.

- **Headers**:
  - `Content-Type: application/json`
  - `X-CSRF-Token: <csrf_token>` (required)
  - `Idempotency-Key: <key>` (optional, strongly recommended for network retries)
- **Status Codes**:
  - `201 Created`: Initial successful creation.
  - `200 OK`: Idempotent replay of an identical prior create.
  - `400 / 422 Unprocessable Content`: Validation failure or conflicting schedule parameters.
  - `403 Forbidden`: Attempting to create for another adult, or attempting child creation without an active `GuardianRelationship`.
  - `404 Not Found`: Household not found or access denied.
  - `409 Conflict`: Reusing an `Idempotency-Key` with a different payload.

#### Request Body
```json
{
  "title": "Evening Walk",
  "description": "Wear N95 mask if AQI > 150",
  "location": "Lodhi Gardens",
  "subject_type": "adult",
  "subject_child_id": null,
  "scheduled_date": "2026-11-26",
  "scheduled_start": null,
  "scheduled_end": null
}
```

*Notes on schedule semantics:*
- **Unscheduled**: Omit or set `scheduled_date`, `scheduled_start`, and `scheduled_end` to `null`.
- **Date-only**: Provide `scheduled_date` (e.g., `"2026-11-26"`). `scheduled_start` and `scheduled_end` must be `null`.
- **Exact instant**: Provide `scheduled_start` (ISO-8601 UTC string). `scheduled_date` must be `null`. `scheduled_end` is optional, but if present must be strictly after `scheduled_start`.

#### Response Body (201 Created)
```json
{
  "id": "7f8b9d3e-1a2c-4e5f-8b9a-0c1d2e3f4a5b",
  "household_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "creator_user_id": "4a7b8c9d-0e1f-2a3b-4c5d-6e7f8a9b0c1d",
  "subject_type": "adult",
  "subject_user_id": "4a7b8c9d-0e1f-2a3b-4c5d-6e7f8a9b0c1d",
  "subject_child_id": null,
  "title": "Evening Walk",
  "description": "Wear N95 mask if AQI > 150",
  "location": "Lodhi Gardens",
  "status": "planned",
  "scheduled_date": "2026-11-26",
  "scheduled_start": null,
  "scheduled_end": null,
  "version": 1,
  "created_at": "2026-11-24T14:30:00.000Z",
  "updated_at": "2026-11-24T14:30:00.000Z"
}
```

---

### 2.2 Retrieve Activity
`GET /api/v1/households/{household_id}/activities/{activity_id}`

Retrieves a single activity by identifier.

- **Status Codes**:
  - `200 OK`: Returned activity representation.
  - `401 Unauthorized`: Not authenticated.
  - `404 Not Found`: Inaccessible, missing, or unauthorized activity (preventing existence disclosure).

---

### 2.3 List Activities
`GET /api/v1/households/{household_id}/activities`

Queries activities with structured filters and bounded pagination.

- **Query Parameters**:
  - `status`: Optional filter (`planned`, `in_progress`, `completed`, `cancelled`).
  - `subject_type`: Optional (`adult` or `child`).
  - `subject_id`: Optional UUID of specific user or child.
  - `from_date`: Optional date (`YYYY-MM-DD`).
  - `to_date`: Optional date (`YYYY-MM-DD`).
  - `limit`: Integer (1 to 100, default 50).
  - `offset`: Integer (ge 0, default 0).
- **Response Structure**:
```json
{
  "activities": [...],
  "total_count": 1,
  "limit": 50,
  "offset": 0
}
```

---

### 2.4 Update Activity (Patch with Concurrency Control)
`PATCH /api/v1/households/{household_id}/activities/{activity_id}`

Updates an activity with optimistic concurrency control. Emits an `activity_updated` domain event.

- **Headers**:
  - `Content-Type: application/json`
  - `X-CSRF-Token: <csrf_token>` (required)
- **Status Codes**:
  - `200 OK`: Update applied and version incremented.
  - `403 Forbidden`: Attempting to edit another adult's activity, or editing a child's activity without active guardianship.
  - `404 Not Found`: Inaccessible or missing activity.
  - `409 Conflict`: Stale version conflict (`expected_version` does not match current record).
  - `422 Unprocessable Content`: Validation error, attempting to clear protected fields, or conflicting set/clear fields.

#### Request Body
```json
{
  "expected_version": 1,
  "location": "Central Park Loop",
  "clear_fields": ["description"]
}
```

*Notes on Patch Semantics:*
- `expected_version` is mandatory.
- Omitted fields remain untouched.
- To unset an optional field (`description`, `location`, `scheduled_date`, `scheduled_start`, `scheduled_end`, or `schedule`), include its name in `clear_fields`.
- Setting a value in the request while also listing it in `clear_fields` will return `422 Unprocessable Content`.

---

## 3. Reproducible Manual HTTP Walkthrough

The following sequence uses `curl` against a local development server running at `http://localhost:8000`. Placeholders:
- `<HOUSEHOLD_ID>`: UUID of the target household.
- `<CSRF_TOKEN>`: Token extracted from the `bw_csrf` cookie.

### Step 1: Register or Login to Obtain Session & CSRF Cookies
```bash
# Register an account and store cookies in cookies.txt
curl -s -i -X POST http://localhost:8000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -H "Origin: http://localhost:5173" \
  -c cookies.txt \
  -d '{
    "display_name": "Priya Sharma",
    "email": "priya.sharma@example.com",
    "password": "Password123"
  }'

# Extract the CSRF cookie value
CSRF_TOKEN=$(grep bw_csrf cookies.txt | awk '{print $7}')
echo "Extracted CSRF Token: $CSRF_TOKEN"
```

### Step 2: Create a Household
```bash
curl -s -i -X POST http://localhost:8000/api/v1/households \
  -H "Content-Type: application/json" \
  -H "Origin: http://localhost:5173" \
  -H "X-CSRF-Token: $CSRF_TOKEN" \
  -b cookies.txt \
  -d '{
    "name": "Sharma Household",
    "timezone": "Asia/Kolkata"
  }' > hh_resp.txt

HOUSEHOLD_ID=$(grep -o '"id":"[^"]*' hh_resp.txt | head -1 | cut -d'"' -f4)
echo "Household ID: $HOUSEHOLD_ID"
```

### Step 3: Create an Activity (with Idempotency Key)
```bash
curl -s -i -X POST "http://localhost:8000/api/v1/households/$HOUSEHOLD_ID/activities" \
  -H "Content-Type: application/json" \
  -H "Origin: http://localhost:5173" \
  -H "X-CSRF-Token: $CSRF_TOKEN" \
  -H "Idempotency-Key: priya-walk-001" \
  -b cookies.txt \
  -d '{
    "title": "Morning Smog-Free Walk",
    "description": "Wear N95 mask",
    "location": "Lodhi Gardens",
    "scheduled_date": "2026-11-26"
  }' > create_resp.txt

ACTIVITY_ID=$(grep -o '"id":"[^"]*' create_resp.txt | head -1 | cut -d'"' -f4)
echo "Activity ID: $ACTIVITY_ID"
cat create_resp.txt
```
*Expected: HTTP/1.1 201 Created and version 1.*

### Step 4: Replay the Same Create Request (Idempotency Safe Retry)
```bash
curl -s -i -X POST "http://localhost:8000/api/v1/households/$HOUSEHOLD_ID/activities" \
  -H "Content-Type: application/json" \
  -H "Origin: http://localhost:5173" \
  -H "X-CSRF-Token: $CSRF_TOKEN" \
  -H "Idempotency-Key: priya-walk-001" \
  -b cookies.txt \
  -d '{
    "title": "Morning Smog-Free Walk",
    "description": "Wear N95 mask",
    "location": "Lodhi Gardens",
    "scheduled_date": "2026-11-26"
  }'
```
*Expected: HTTP/1.1 200 OK returning the same activity ID without duplicate creation.*

### Step 5: Retrieve and List Activities
```bash
# Get single activity
curl -s -i -X GET "http://localhost:8000/api/v1/households/$HOUSEHOLD_ID/activities/$ACTIVITY_ID" \
  -b cookies.txt

# List activities
curl -s -i -X GET "http://localhost:8000/api/v1/households/$HOUSEHOLD_ID/activities?limit=10" \
  -b cookies.txt
```

### Step 6: Edit the Activity (Patch with Expected Version)
```bash
curl -s -i -X PATCH "http://localhost:8000/api/v1/households/$HOUSEHOLD_ID/activities/$ACTIVITY_ID" \
  -H "Content-Type: application/json" \
  -H "Origin: http://localhost:5173" \
  -H "X-CSRF-Token: $CSRF_TOKEN" \
  -b cookies.txt \
  -d '{
    "expected_version": 1,
    "location": "Nehru Park Track"
  }'
```
*Expected: HTTP/1.1 200 OK with version advanced to 2.*

### Step 7: Demonstrate Stale-Version Conflict Rejection
```bash
curl -s -i -X PATCH "http://localhost:8000/api/v1/households/$HOUSEHOLD_ID/activities/$ACTIVITY_ID" \
  -H "Content-Type: application/json" \
  -H "Origin: http://localhost:5173" \
  -H "X-CSRF-Token: $CSRF_TOKEN" \
  -b cookies.txt \
  -d '{
    "expected_version": 1,
    "title": "Concurrent Overwrite Attempt"
  }'
```
*Expected: HTTP/1.1 409 Conflict with detail: "Stale version conflict. Target record is version 2, but request expected 1."*

---

## 4. Frontend Integration Notes

When connecting frontend components to these routes via `frontend/src/api/client.ts`:

1. **CSRF & Origin Header**:
   - The central `apiClient` automatically extracts `bw_csrf` and populates `X-CSRF-Token` on `POST` and `PATCH` requests. No manual header formatting is required if `skipCsrf: false`.
2. **Optimistic Concurrency**:
   - Cache the `version` property from the activity response.
   - When submitting edit requests, include `expected_version: currentActivity.version`.
   - On HTTP `409 Conflict`, reload the latest activity state and notify the user of concurrent changes.
3. **Idempotency Keys**:
   - For creation forms, generate a unique key (e.g. `crypto.randomUUID()`) when the user opens or submits the form.
   - Pass this in `options.headers = { 'Idempotency-Key': formIdempotencyKey }`.
   - If a network error or timeout occurs, retrying with the same key safely returns the created activity without duplicate records.
4. **Context Switching**:
   - The route is scoped by `:household_id`. Whenever the active household switcher changes context, all activity queries must re-scope to the new ID, immediately dropping stale activity records from memory.

---

## 5. Phase 3A.1 Assistant Interpretation & Hybrid Contracts

The Assistant Interpretation endpoint (`POST /api/v1/households/{household_id}/assistant/interpret`) operates under the versioned schema contract `2026-11-24.v2` and incorporates the following domain and hybrid response semantics:

### 5.1 Hybrid Response Contract
Model responses generate both structured operational data and a concise user-facing explanation (`assistant_message`) in a single inference call:
```json
{
  "decision": "propose",
  "assistant_message": "I've drafted a morning jog for tomorrow at Central Park.",
  "operations": [
    {
      "operation": "create_activity",
      "title": "Morning Jog",
      "location": "Central Park",
      "subject_type": "adult",
      "schedule_type": "date_only",
      "scheduled_date": "2026-11-25",
      "evidence": [{"quote": "Morning Jog"}]
    }
  ]
}
```

### 5.2 Operation-Specific Separation
- **`create_activity`**: Forbids `target_activity_id`. Any presence of a target ID or placeholder (such as `"none"` or `"null"`) is rejected. Misleading fallback titles (such as `"Activity"`, `"Unscheduled"`, or `"none"`) are strictly rejected by domain validation.
- **`update_activity`**: Strictly requires a valid `target_activity_id` matching an authorized candidate activity provided in the context. Placeholders like `"none"` are rejected.
- **`clarify`**: User-facing questions must never request raw technical IDs or UUIDs from users. Must ask contextual questions based on titles or times.

### 5.3 Schedule Constraint Semantics Matrix
| Schedule Type | `scheduled_date` | `scheduled_start` | `scheduled_end` | `duration_minutes` | Rules / Notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `unscheduled` | `null` | `null` | `null` | `null` | Floating task without assigned date or time. |
| `date_only` | Required (YYYY-MM-DD) | `null` | `null` | `null` | Day-bound task; exact start/end forbidden. |
| `exact_time` | `null` | Required (ISO 8601 UTC) | Optional (ISO 8601 UTC) | Optional (int) | Must use `scheduled_start`. If both `end` and `duration` present, they must be consistent. |

### 5.4 Constraint Support Matrix
- **Supported Constraints**: Exact start datetime, scheduled date, duration in minutes, clearable fields (`description`, `location`, `schedule`, `scheduled_date`, `scheduled_start`, `scheduled_end`), subject write permissions.
- **Unresolved Constraints**: Any unsupported constraint extracted from user text (e.g. `recurrence`, `conditional_weather`, `flexibility_window`) is captured in `unresolved_constraints` (`constraint_type`, `raw_expression`, `reason`) rather than being dropped or coerced into invalid schedule fields.

### 5.5 Rich Interpretation Context Envelope
Interpretation requests provide a structured context envelope supporting multi-turn drafts:
- `original_request_text`: Raw original user request.
- `accumulated_draft`: Partially validated draft from prior turns (`PartialDraftActivity`).
- `pending_question`: Previous clarification question asked by the assistant.
- `unresolved_fields`: List of fields that still require user input.
- `previous_assistant_message`: Prior conversational response from the assistant.
- `recent_turns`: Bounded window of recent turns (`ConversationTurnSummary` with `turn_id`, `role`, `text`).

