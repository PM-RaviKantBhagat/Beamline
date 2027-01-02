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
    assert "/api/v1/operations/assignees" in paths
    assert "/api/v1/operations/sla-policy" in paths
    assert "/api/v1/operations/sla/evaluate" in paths
    assert "/api/v1/notifications" in paths
    assert "/api/v1/work-orders/{work_order_id}/verify" in paths
    assert "/api/v1/tickets" in paths
    assert "/api/v1/tickets/{ticket_id}/transition" in paths
    assert "/api/v1/tickets/{ticket_id}/assign" in paths
    assert "/api/v1/tasks" in paths
    assert "/api/v1/activity" in paths
    assert "/api/v1/work-orders" in paths
    assert "/api/v1/work-orders/{work_order_id}/respond" in paths
    assert "/api/v1/notifications/{notification_id}/read" in paths


def test_business_minutes_skip_non_business_days_and_holidays():
    from datetime import datetime, timezone
    from app.operations import add_business_minutes

    start = datetime(2027, 1, 1, 10, 0, tzinfo=timezone.utc)  # Friday, India local afternoon
    due = add_business_minutes(start, 600, "Asia/Kolkata", [0, 1, 2, 3, 4],
                               "09:00", "18:00", ["2027-01-04"])
    assert due.isoformat().startswith("2027-01-05")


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


def test_sla_weekday_mapping_uses_monday_zero_consistently():
    from datetime import datetime, timezone
    from app.operations import add_business_minutes

    # Monday is weekday 0; Tuesday is weekday 1. A Monday-only calendar
    # must roll a Tuesday request forward to the following Monday.
    start = datetime(2027, 1, 5, 10, 0, tzinfo=timezone.utc)
    due = add_business_minutes(start, 60, "UTC", [0], "09:00", "18:00", [])
    assert due.isoformat().startswith("2027-01-11T10:00:00")


def test_cors_allows_put_for_sla_policy_updates():
    from app.main import app

    cors = next(m for m in app.user_middleware if m.cls.__name__ == "CORSMiddleware")
    assert "PUT" in cors.kwargs["allow_methods"]


def test_p0_deadlines_use_elapsed_time_not_business_calendar():
    from datetime import datetime, timezone
    from app.operations import calculate_sla_deadline

    start = datetime(2027, 1, 2, 23, 30, tzinfo=timezone.utc)  # Saturday night
    response_due = calculate_sla_deadline(start, 60, "P0", "UTC", [0], "09:00", "18:00", [])
    resolution_due = calculate_sla_deadline(start, 240, "P0", "UTC", [0], "09:00", "18:00", [])

    assert response_due == datetime(2027, 1, 3, 0, 30, tzinfo=timezone.utc)
    assert resolution_due == datetime(2027, 1, 3, 3, 30, tzinfo=timezone.utc)


def test_non_p0_deadlines_still_use_business_calendar():
    from datetime import datetime, timezone
    from app.operations import calculate_sla_deadline

    start = datetime(2027, 1, 2, 10, 0, tzinfo=timezone.utc)  # Saturday
    due = calculate_sla_deadline(start, 60, "P1", "UTC", [0], "09:00", "18:00", [])
    assert due == datetime(2027, 1, 4, 10, 0, tzinfo=timezone.utc)


def test_sla_worker_interval_has_safe_minimum():
    from app.sla_worker import interval_seconds

    assert interval_seconds >= 15


def test_sla_worker_exposes_cycle_entrypoint():
    from app.sla_worker import run_cycle

    assert callable(run_cycle)


def test_ticket_attachment_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/tickets/{ticket_id}/attachments" in paths
    assert "/api/v1/tickets/{ticket_id}/attachments/{attachment_id}/download" in paths


def test_attachment_filename_is_sanitized_and_storage_key_is_not_a_path():
    from app.attachments import safe_filename, attachment_path
    from fastapi import HTTPException

    assert safe_filename("../../evidence photo.png") == "evidence_photo.png"
    try:
        attachment_path("../outside")
        assert False, "unsafe storage key should be rejected"
    except HTTPException as exc:
        assert exc.status_code == 404


def test_attachment_allowlist_and_limit_are_explicit():
    from app.attachments import ALLOWED_CONTENT_TYPES, MAX_ATTACHMENT_BYTES

    assert {"image/jpeg", "image/png", "image/webp", "application/pdf", "text/plain"} == set(ALLOWED_CONTENT_TYPES)
    assert MAX_ATTACHMENT_BYTES == 10 * 1024 * 1024


def test_voice_intake_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/voice-intakes" in paths
    assert "/api/v1/voice-intakes/{intake_id}/transcript" in paths
    assert "/api/v1/voice-intakes/{intake_id}/ticket" in paths


def test_voice_intake_audio_allowlist_and_size_limit():
    from app.voice_intake import ALLOWED_AUDIO_TYPES, MAX_AUDIO_BYTES
    assert "audio/webm" in ALLOWED_AUDIO_TYPES
    assert "audio/wav" in ALLOWED_AUDIO_TYPES
    assert "audio/mpeg" in ALLOWED_AUDIO_TYPES
    assert MAX_AUDIO_BYTES == 25 * 1024 * 1024


def test_voice_intake_filename_is_sanitized():
    from app.voice_intake import safe_audio_name
    assert safe_audio_name("../../voice note 1.webm") == "voice_note_1.webm"


def test_incident_routes_are_registered():
    paths = app.openapi()["paths"]
    assert "/api/v1/tickets/{ticket_id}/similar" in paths
    assert "/api/v1/incidents" in paths
    assert "/api/v1/incidents/{incident_id}" in paths


def test_incident_payload_requires_multiple_tickets_and_valid_category():
    from app.incidents import IncidentCreate
    from pydantic import ValidationError
    from uuid import uuid4

    try:
        IncidentCreate(title="Water supply outage",category="Water",ticket_ids=[uuid4()])
        assert False, "incident grouping must require at least two tickets"
    except ValidationError:
        pass
    payload = IncidentCreate(title="Water supply outage",category="Water",ticket_ids=[uuid4(),uuid4()])
    assert len(payload.ticket_ids) == 2


def test_sla_worker_continues_after_one_society_fails(monkeypatch):
    from app import sla_worker

    tenants = [
        {"society_id": "society-one", "manager_user_id": "manager-one"},
        {"society_id": "society-two", "manager_user_id": "manager-two"},
    ]

    class FakeResult:
        def mappings(self):
            return self
        def all(self):
            return tenants

    class FakeAuthSession:
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return False
        def execute(self, *_args, **_kwargs):
            return FakeResult()

    monkeypatch.setattr(sla_worker, "AuthSessionLocal", FakeAuthSession)
    processed = []

    def evaluate(society_id, manager_user_id):
        processed.append((society_id, manager_user_id))
        if society_id == "society-one":
            raise RuntimeError("simulated tenant database failure")
        return {"checked_tickets": 4, "new_escalations": 2}

    monkeypatch.setattr(sla_worker, "evaluate_society", evaluate)
    result = sla_worker.run_cycle()

    assert processed == [("society-one", "manager-one"), ("society-two", "manager-two")]
    assert result == {
        "societies": 1, "checked_tickets": 4, "new_escalations": 2, "failed_societies": 1
    }


def test_production_runtime_rejects_owner_seed_credential():
    import pytest
    from app.config import Settings, validate_runtime_settings

    with pytest.raises(RuntimeError, match="SEED_DATABASE_URL"):
        validate_runtime_settings(Settings(
            app_env="production",
            seed_database_url="postgresql+psycopg://beamline_owner:secret@db/beamline",
        ))


def test_development_runtime_can_use_explicit_one_shot_seed_credential():
    from app.config import Settings, validate_runtime_settings

    validate_runtime_settings(Settings(
        app_env="development",
        seed_database_url="postgresql+psycopg://beamline_owner:local@localhost/beamline",
    ))
