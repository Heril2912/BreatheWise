# BreatheWise Frontend–Backend API Contracts

This document reflects the verified runtime API surface implemented by `backend/app/` and consumed by `frontend/src/api/`.

> **Auth & CSRF Convention:** Authenticated endpoints use HTTP-only session cookies plus a double-submit CSRF token (`X-CSRF-Token`) automatically attached by `apiClient` in `frontend/src/api/client.ts`. All household-scoped routes take `{household_id}` as a UUID path parameter.

---

## 1. Identity & Authentication (`frontend/src/api/auth.ts`)

| Endpoint | Method | Purpose | Notes |
| --- | --- | --- | --- |
| `/api/v1/auth/register` | `POST` | Register adult account & receive recovery codes | Minimum password length is `8` (`backend/app/core/config.py`) |
| `/api/v1/auth/login` | `POST` | Sign in with email + password | Sets session + CSRF cookies |
| `/api/v1/auth/logout` | `POST` | Sign out current session | Clears session cookies |
| `/api/v1/auth/me` | `GET` | Fetch current authenticated user profile | Returns `401` when logged out |
| `/api/v1/auth/sessions` | `GET` | List active sessions | Supports single/all revocation |
| `/api/v1/auth/sessions/revoke-all` | `POST` | Sign out everywhere | Invalidates all active refresh tokens |
| `/api/v1/auth/recovery/regenerate` | `POST` | Regenerate one-time recovery codes | Requires current password |
| `/api/v1/auth/password/recover` | `POST` | Reset password with a recovery code | Enforces `minLength = 8` |

> **Important:** `GET /api/v1/auth/config` is **not** implemented on the backend; `frontend/src/shared/passwordPolicy.ts` defaults to `minLength: 8`.

---

## 2. Households, Members & Guardianship (`frontend/src/api/households.ts`)

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/v1/households` | `GET`, `POST` | List user households / create new household |
| `/api/v1/households/{id}` | `GET`, `PATCH` | Fetch or update household settings (name, timezone) |
| `/api/v1/households/{id}/members` | `GET` | List household adult members |
| `/api/v1/households/{id}/members/{user_id}` | `PATCH`, `DELETE` | Change adult role or remove member (admin) |
| `/api/v1/households/{id}/leave` | `POST` | Leave active household |
| `/api/v1/households/{id}/invitations` | `GET`, `POST` | List or generate household invitation codes (admin) |
| `/api/v1/households/{id}/invitations/{inv_id}` | `DELETE` | Revoke pending invitation |
| `/api/v1/households/join` | `POST` | Join household via invitation token |
| `/api/v1/households/{id}/children` | `GET`, `POST` | List or create managed child profiles |
| `/api/v1/households/{id}/children/{child_id}/guardian-invitations` | `POST` | Invite adult co-guardian for child |
| `/api/v1/households/{id}/guardian-invitations/pending` | `GET` | List pending guardian invitations for current adult |
| `/api/v1/households/{id}/guardian-invitations/{inv_id}/respond` | `POST` | Accept or decline guardianship |

---

## 3. Household Planner Activities (`frontend/src/api/assistant.ts`)

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/v1/households/{id}/activities` | `GET`, `POST` | List (`scheduled_date_from`, `scheduled_date_to`, `include_unscheduled`, `status`, `q`, `limit`, `offset`) or create activity |
| `/api/v1/households/{id}/activities/{activity_id}` | `GET`, `PATCH` | Read detail or update (`expected_version` optimistic concurrency; returns `409` on conflict) |
| `/api/v1/households/{id}/activities/{activity_id}/cancel` | `POST` | Cancel planned/in-progress activity (`expected_version`) |
| `/api/v1/households/{id}/activities/{activity_id}/complete` | `POST` | Mark activity completed (`expected_version`, optional `completion_time`) |
| `/api/v1/households/{id}/activities/{activity_id}/reopen` | `POST` | Reopen completed/cancelled activity (`expected_version`, `target_status`) |
| `/api/v1/households/{id}/activities/{activity_id}/progress` | `GET`, `POST` | List progress logs or report duration/count progress (`expected_version`) |
| `/api/v1/households/{id}/activities/{activity_id}/progress/{report_id}/correct` | `POST` | Correct an active progress report (`expected_version`, `report_expected_version`) |
| `/api/v1/households/{id}/activities/permanent-delete` | `POST` | Batch delete activities (`items: [{ activity_id, expected_version }]`) |

---

## 4. AI Assistant & Local Speech (`frontend/src/api/assistant.ts`)

BreatheWise runs a local speech & reasoning stack (Moonshine STT + LM Studio + Kokoro TTS) proxied through FastAPI:

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/v1/households/{id}/assistant/conversations/sessions` | `POST` | Start or resume continuous voice conversation (`timezone`, `resume_existing`) |
| `/api/v1/households/{id}/assistant/conversations/sessions/{conv_id}` | `GET` | Reconcile authoritative conversation session state & `revision` |
| `/api/v1/households/{id}/assistant/conversations/sessions/{conv_id}/policy` | `PATCH` | Update `ask_before_saving` policy (`expected_revision`) |
| `/api/v1/households/{id}/assistant/conversations/sessions/{conv_id}/turns` | `POST` | Submit finalized user turn (`text`, `turn_id`, `expected_revision`) |
| `/api/v1/households/{id}/assistant/conversations/sessions/{conv_id}/end` | `POST` | End active conversation session |
| `/api/v1/households/{id}/assistant/transcribe` | `POST` | Multipart WAV upload -> local Moonshine STT transcript |
| `/api/v1/households/{id}/assistant/synthesize-speech` | `POST` | Text -> local Kokoro TTS `audio/wav` stream |
| `/api/v1/households/{id}/assistant/interpret` | `POST` | Single-turn typed workflow interpretation fallback |
| `/api/v1/households/{id}/assistant/workflows/{wf_id}` | `GET` | Fetch workflow state |
| `/api/v1/households/{id}/assistant/clarifications/reply` | `POST` | Submit clarification answer (`workflow_id`, `expected_revision`, `clarification_id`, `reply_text`) |
| `/api/v1/households/{id}/assistant/proposals/{prop_id}/apply` | `POST` | Apply pending proposal (`expected_revision`; idempotent per proposal record) |
| `/api/v1/households/{id}/assistant/proposals/{prop_id}/reject` | `POST` | Reject/discard pending proposal (`expected_revision`, optional `reason`) |

Supported proposal operations in `ValidatedPreviewOperation`:
- `create_activity`
- `update_activity`
- `cancel_activity`
- `complete_activity`
- `reopen_activity`
- `report_progress`
- `correct_progress`

---

## 5. Journeys & Home Air Backend Status

- **Journeys (`frontend/src/api/journeys.ts`):** Backend `backend/app/modules/journeys/router.py` currently implements `/api/v1/households/{id}/activities/{activity_id}/travel-consent` only. General weekly eco-journey CRUD endpoints (`/journeys`) are **not yet implemented** on the backend; live mode surfaces a clear unavailable state (`404`/`501`) rather than silently falling back to mock data.
- **Home Air (`frontend/src/api/homeAir.ts`):** `backend/app/modules/home_air/` does not yet expose HTTP endpoints; live mode surfaces an honest unavailable state (`404`/`501`) and suppresses unbacked sidebar badges unless explicit DEV `?fixture=1` or mock env flags are active.
