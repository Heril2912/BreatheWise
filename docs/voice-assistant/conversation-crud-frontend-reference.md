# BreatheWise Conversational CRUD & Query — Frontend Reference

This document summarizes the complete frontend pipeline for conversational activity **create, read/query, update, cancel, and permanent delete**, along with the exact files involved.

---

## 1. End-to-End Frontend Flow

1. **API Client** (`frontend/src/api/assistant.ts`):
   - `submitFinalizedConversationTurn(householdId, sessionId, payload)` -> `POST /api/v1/households/{householdId}/assistant/conversations/sessions/{sessionId}/turns`
   - `fetchActivitiesList(householdId, params)` -> `GET /api/v1/households/{householdId}/activities`
   - `fetchActivityDetail(householdId, activityId)` -> `GET /api/v1/households/{householdId}/activities/{activityId}`
   - `createActivity(householdId, payload)` -> `POST /api/v1/households/{householdId}/activities`
   - `updateActivity(householdId, activityId, payload)` -> `PATCH /api/v1/households/{householdId}/activities/{activityId}`
   - `cancelActivity(householdId, activityId, expectedVersion)` -> `PATCH` with `status: 'cancelled'`
   - `permanentDeleteActivities(householdId, items)` -> `POST /api/v1/households/{householdId}/activities/permanent-delete`
2. **Conversation UI** (`frontend/src/features/planner/voice/ConversationPage.tsx`):
   - Manages voice capture, typed input, session lifecycle, and renders turn outcomes:
     - `query` results (`matching_activities`, `total_matches`)
     - `saved` / `proposal` cards
     - `clarify` prompts
     - Kokoro TTS playback & captions
3. **Activities Management UI** (`frontend/src/features/planner/ActivitiesPage.tsx`):
   - Displays household-scoped activities formatted in `householdTimezone` via `Intl.DateTimeFormat`.
   - Supports search (`q`), status/date filters, pagination (`PAGE_LIMIT = 20`), manual create/edit/cancel, and checkbox-based permanent delete.

---

## 2. Key Frontend Files

- [assistant.ts](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/api/assistant.ts)
- [ConversationPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/voice/ConversationPage.tsx)
- [ActivitiesPage.tsx](file:///Users/herilvyas/Desktop/BreatheWise/frontend/src/features/planner/ActivitiesPage.tsx)
