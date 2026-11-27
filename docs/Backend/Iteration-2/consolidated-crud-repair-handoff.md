 # BreatheWise Consolidated Conversational CRUD Repair Handoff

## 1. Requirement-by-Requirement Evidence Table
| Requirement | Code Location | Verification | Remaining Blocker |
| --- | --- | --- | --- |
| Update-only semantics (no create fallback) | `backend/app/ai/service.py:_parse_payload`, `backend/app/ai/proposal_validator.py` | **Deterministic**: `test_yoga_update_regression.py` | Live LM Studio + PostgreSQL |
| Cancelled excluded from active list by default | `backend/app/modules/planner/service.py:list_activities` (`notin_([COMPLETED, CANCELLED])`) | **Implemented** | Live PostgreSQL + browser refresh |
| Invented ID (`"yoga_tomorrow"`) rejected | `backend/app/ai/service.py:_parse_payload` | **Deterministic**: `test_invented_target_id_on_cancel_rejected_as_invalid_provider_output` | Live LM Studio + PostgreSQL |
| Family/operation `Literal` enforcement | `backend/app/ai/schemas.py:CrudFamilyEnum`, `RawProposedOperation` | **Deterministic**: `test_crud_contracts_8b1.py` | None |
| Non-CRUD outcomes (`clarify`, `no_action`) | `backend/app/ai/schemas.py:RawClarifyDecision`, `RawNoActionDecision` | **Deterministic**: `test_crud_contracts_8b1.py` | Live LM Studio |

## 2. Local Live Verification Steps
1. `cd backend && .venv/bin/alembic upgrade head`
2. `cd backend && .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000`
3. `cd frontend && npm run dev`
4. In the browser conversation, create `"add yoga tomorrow morning at 9 a.m"`, update `"Set yoga tomorrow at 10 am"`, and cancel `"Cancel yoga for tomorrow"`, confirming the same activity ID and immediate removal from the active activities table.
