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
    assert "/api/v1/operations/command-center" in paths\n    assert "/api/v1/operations/assignees" in paths
    assert "/api/v1/work-orders/{work_order_id}/verify" in paths
    assert "/api/v1/tickets" in paths
    assert "/api/v1/tickets/{ticket_id}/transition" in paths
    assert "/api/v1/tickets/{ticket_id}/assign" in paths
    assert "/api/v1/tasks" in paths
    assert "/api/v1/activity" in paths
    assert "/api/v1/work-orders" in paths
    assert "/api/v1/work-orders/{work_order_id}/respond" in paths
    assert "/api/v1/notifications/{notification_id}/read" in paths


def test_work_order_state_machine_rejects_skipped_and_terminal_transitions():
    from app.operations import can_transition_work_order

    assert can_transition_work_order("offered", "acknowledged")
    assert can_transition_work_order("offered", "declined")
    assert can_transition_work_order("acknowledged", "in_progress")
    assert can_transition_work_order("blocked", "completed")
    assert not can_transition_work_order("offered", "completed")
    assert not can_transition_work_order("completed", "in_progress")
    assert not can_transition_work_order("verified", "completed")


def test_assignee_transition_scope_is_limited_to_assigned_resources():
    from app.operations import can_assignee_update_ticket

    assert can_assignee_update_ticket(
        role="direct_staff", user_id="staff-1", assigned_user_id="staff-1",
        is_vendor_owner=False, target="in_progress"
    )
    assert not can_assignee_update_ticket(
        role="direct_staff", user_id="staff-2", assigned_user_id="staff-1",
        is_vendor_owner=False, target="in_progress"
    )
    assert can_assignee_update_ticket(
        role="vendor", user_id="vendor-user", assigned_user_id=None,
        is_vendor_owner=True, target="resolved_pending_confirmation"
    )
    assert not can_assignee_update_ticket(
        role="vendor", user_id="other-vendor", assigned_user_id=None,
        is_vendor_owner=False, target="in_progress"
    )
    assert not can_assignee_update_ticket(
        role="vendor", user_id="vendor-user", assigned_user_id=None,
        is_vendor_owner=True, target="closed"
    )
