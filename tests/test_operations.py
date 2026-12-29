from app.main import app
from app.operations import TRANSITIONS


def test_ticket_lifecycle_has_expected_terminal_and_reopen_paths():
    assert "triaged" in TRANSITIONS["new"]
    assert "resolved_pending_confirmation" in TRANSITIONS["in_progress"]
    assert "closed" in TRANSITIONS["resolved_pending_confirmation"]
    assert "reopened" in TRANSITIONS["closed"]
    assert TRANSITIONS["cancelled"] == set()


def test_core_operations_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/operations/command-center" in paths
    assert "/api/v1/tickets" in paths
    assert "/api/v1/tickets/{ticket_id}/transition" in paths
    assert "/api/v1/tickets/{ticket_id}/assign" in paths
    assert "/api/v1/tasks" in paths
    assert "/api/v1/activity" in paths
    assert "/api/v1/work-orders" in paths
    assert "/api/v1/work-orders/{work_order_id}/respond" in paths
    assert "/api/v1/notifications/{notification_id}/read" in paths


def test_assignee_transition_scope_is_limited_to_assigned_resources():
    from app.operations import MANAGER_ROLES
    assert "vendor" not in MANAGER_ROLES
    assert "direct_staff" not in MANAGER_ROLES
