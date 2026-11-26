"""
Focused tests for Phase 8D: Transactional CRUD boundaries and idempotency.
"""

from __future__ import annotations

from pathlib import Path


def test_activity_service_has_no_premature_commits():
    service_src = Path("backend/app/modules/planner/service.py").read_text()
    assert "db.commit(" not in service_src


def test_apply_proposal_wired_in_router_and_orchestrator():
    router_src = Path("backend/app/ai/router.py").read_text()
    orch_src = Path("backend/app/ai/turn_orchestrator.py").read_text()
    assert "WorkflowService.apply_proposal" in router_src
    assert "WorkflowService.apply_proposal" in orch_src
