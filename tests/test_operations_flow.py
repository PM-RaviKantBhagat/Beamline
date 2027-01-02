"""End-to-end API tests against the seeded database, through real login and RLS."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.db import SessionLocal, set_request_context
from app.main import app
from app.security import decode_access_token

API = "/api/v1"


def sign_in(role: str, email: str) -> TestClient:
    client = TestClient(app)
    response = client.post(f"{API}/auth/login", json={
        "email": f"{email}@greenwood.demo", "password": "GreenwoodDemo!2026", "role": role})
    assert response.status_code == 200
    return client


def audit_actions(entity_id: str) -> list[str]:
    manager = decode_access_token(sign_in("manager", "manager").cookies["beamline_session"])
    with SessionLocal() as db:
        set_request_context(db, user_id=manager["sub"], society_id=manager["society_id"], role="manager")
        return list(db.execute(text("select action from audit_logs where entity_id=:id order by created_at"),
                               {"id": entity_id}).scalars())


def create_ticket(resident: TestClient) -> str:
    response = resident.post(f"{API}/tickets", json={
        "title": "Kitchen sink leak", "description": "Water leaking under the sink", "category": "Plumbing"})
    assert response.status_code == 201
    return response.json()["data"]["id"]


def test_ticket_list_works_for_every_role_and_is_scoped():
    ticket_id = create_ticket(sign_in("owner", "resident"))
    sees_ticket = {}
    for role, email in [("manager", "manager"), ("secretary", "secretary"), ("treasurer", "treasurer"),
                        ("owner", "resident"), ("tenant", "tenant"), ("vendor", "vendor"), ("direct_staff", "staff")]:
        response = sign_in(role, email).get(f"{API}/tickets")
        assert response.status_code == 200, role
        sees_ticket[role] = ticket_id in {t["id"] for t in response.json()["data"]}
    assert sees_ticket == {"manager": True, "secretary": True, "treasurer": False, "owner": True,
                           "tenant": False, "vendor": False, "direct_staff": False}


def test_ticket_list_status_filter():
    resident = sign_in("owner", "resident")
    ticket_id = create_ticket(resident)
    new = resident.get(f"{API}/tickets", params={"status_filter": "new"}).json()["data"]
    assert ticket_id in {t["id"] for t in new}
    assert {t["status"] for t in new} == {"new"}
    closed = resident.get(f"{API}/tickets", params={"status_filter": "closed"}).json()["data"]
    assert ticket_id not in {t["id"] for t in closed}


def test_complaint_to_resolution_timeline_visibility_and_audit():
    resident, manager, staff = sign_in("owner", "resident"), sign_in("manager", "manager"), sign_in("direct_staff", "staff")
    ticket_id = create_ticket(resident)
    ticket = f"{API}/tickets/{ticket_id}"
    assert manager.post(f"{ticket}/transition", json={
        "to_status": "triaged", "reason": "Flat has unpaid dues", "resident_update": "We are arranging a plumber"}).status_code == 200
    staff_id = manager.get(f"{API}/operations/assignees").json()["data"]["staff"][0]["id"]
    assigned = manager.post(f"{ticket}/assign", json={"assignee_user_id": staff_id, "instructions": "Fix the leak"})
    assert assigned.status_code == 201
    work_order_id = assigned.json()["data"]["work_order"]["id"]

    # The assignee can open the ticket although the reporter's user row is hidden from them.
    detail = staff.get(ticket)
    assert detail.status_code == 200
    assert detail.json()["data"]["ticket"]["reporter_name"] == "Resident"
    assert ticket_id in {t["id"] for t in staff.get(f"{API}/tickets").json()["data"]}

    for body in ({"action": "acknowledge"}, {"action": "start"}, {"action": "complete", "completion_notes": "Washer replaced"}):
        assert staff.post(f"{API}/work-orders/{work_order_id}/respond", json=body).status_code == 200
    updates = [n for n in resident.get(f"{API}/notifications").json()["data"] if n["entity_id"] == work_order_id]
    assert len(updates) == 3
    assert manager.post(f"{API}/work-orders/{work_order_id}/verify").status_code == 200
    assert resident.post(f"{ticket}/transition", json={"to_status": "reopened", "reason": "Still leaking"}).status_code == 200

    events = resident.get(ticket).json()["data"]["events"]
    assert [e["to_status"] for e in events] == [
        "new", "triaged", "assigned", "acknowledged", "in_progress", "resolved_pending_confirmation", "closed", "reopened"]
    assert events[1]["message"] == "We are arranging a plumber"
    assert events[1]["actor_name"] == "Society team"
    assert events[-1]["message"] == "Still leaking"
    assert "unpaid dues" not in resident.get(ticket).text
    assert "unpaid dues" in manager.get(ticket).text
    assert sign_in("tenant", "tenant").get(ticket).status_code == 404

    assert audit_actions(ticket_id) == ["ticket.create", "ticket.transition", "ticket.assign", "ticket.transition"]
    assert audit_actions(work_order_id) == [
        "work_order.acknowledge", "work_order.start", "work_order.complete", "work_order.verify"]


def test_logout_revokes_a_copied_token_and_is_audited():
    resident = sign_in("owner", "resident")
    other_session = sign_in("owner", "resident")
    token = resident.cookies["beamline_session"]
    copied = {"Authorization": f"Bearer {token}"}
    assert TestClient(app).get(f"{API}/auth/me", headers=copied).status_code == 200
    assert resident.post(f"{API}/auth/logout").status_code == 200
    for path in ("/auth/me", "/tickets"):
        assert TestClient(app).get(f"{API}{path}", headers=copied).status_code == 401
    assert resident.post(f"{API}/auth/logout").status_code == 200
    assert TestClient(app).post(f"{API}/auth/logout", headers=copied).status_code == 200
    assert other_session.get(f"{API}/auth/me").status_code == 200
    assert audit_actions(decode_access_token(token)["jti"]) == ["auth.login", "auth.logout"]


def test_rejected_change_is_not_audited():
    resident = sign_in("owner", "resident")
    ticket_id = create_ticket(resident)
    assert resident.post(f"{API}/tickets/{ticket_id}/transition", json={"to_status": "triaged"}).status_code == 403
    assert audit_actions(ticket_id) == ["ticket.create"]


def test_audit_log_is_hidden_from_residents():
    claims = decode_access_token(sign_in("owner", "resident").cookies["beamline_session"])
    with SessionLocal() as db:
        set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"], role="owner", flat_id=claims["flat_id"])
        assert db.execute(text("select count(*) from audit_logs")).scalar_one() == 0


def test_staff_can_only_notify_the_reporter_of_their_own_work():
    manager = sign_in("manager", "manager")
    staff = decode_access_token(sign_in("direct_staff", "staff").cookies["beamline_session"])
    tenant = decode_access_token(sign_in("tenant", "tenant").cookies["beamline_session"])
    ticket_id = create_ticket(sign_in("owner", "resident"))
    assert manager.post(f"{API}/tickets/{ticket_id}/transition", json={"to_status": "triaged"}).status_code == 200
    assert manager.post(f"{API}/tickets/{ticket_id}/assign", json={
        "assignee_user_id": staff["sub"], "instructions": "Fix the leak"}).status_code == 201
    with SessionLocal() as db:
        set_request_context(db, user_id=staff["sub"], society_id=staff["society_id"], role="direct_staff")
        with pytest.raises(ProgrammingError, match="row-level security"):
            db.execute(text("""insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
              values(:sid,:to,'x','x','ticket','ticket',:id)"""),
              {"sid": staff["society_id"], "to": tenant["sub"], "id": ticket_id})


def test_sla_policy_can_be_saved_exactly_as_it_was_loaded():
    manager = sign_in("manager", "manager")
    url = f"{API}/operations/sla-policy"
    original = manager.get(url).json()["data"]
    if original["updated_at"] is None:  # Nothing saved yet, so these are the defaults: Monday to Saturday.
        assert original["business_days"] == [0, 1, 2, 3, 4, 5]
    assert manager.put(url, json={**original, "business_start": "08:30", "business_end": "19:00"}).status_code == 200
    loaded = manager.get(url).json()["data"]
    assert (loaded["business_start"], loaded["business_end"]) == ("08:30:00", "19:00:00")
    saved = manager.put(url, json=loaded)
    assert saved.status_code == 200
    assert saved.json()["data"]["business_start"] == "08:30:00"
    for bad in ("9am", "25:00", "09:00:00:00", ""):
        assert manager.put(url, json={**loaded, "business_start": bad}).status_code == 422
    assert sign_in("owner", "resident").put(url, json=loaded).status_code == 403
    assert manager.put(url, json=original).status_code == 200
    manager_claims = decode_access_token(manager.cookies["beamline_session"])
    policy_audits = audit_actions(manager_claims["society_id"])
    assert policy_audits.count("sla_policy.update") >= 3


def test_sla_worker_escalates_once_without_the_owner_login():
    from app import sla_worker
    from app.auth_db import AuthSessionLocal

    resident, manager = sign_in("owner", "resident"), sign_in("manager", "manager")
    ticket_id = create_ticket(resident)
    claims = decode_access_token(manager.cookies["beamline_session"])
    with SessionLocal() as db:
        set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"], role="manager")
        db.execute(text("update tickets set response_due_at=now()-interval '1 day' where id=:id"), {"id": ticket_id})
        db.commit()
    assert sla_worker.run_cycle()["new_escalations"] >= 1
    assert sla_worker.run_cycle()["new_escalations"] == 0
    alerts = [n for n in manager.get(f"{API}/notifications").json()["data"] if n["entity_id"] == ticket_id]
    assert [n["category"] for n in alerts] == ["sla"]
    assert not hasattr(sla_worker, "discovery_engine")
    for statement in ("select count(*) from tickets", "update societies set name=name"):
        with AuthSessionLocal() as db, pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(text(statement))



def test_manager_can_group_repeat_tickets_and_audit_incident_lifecycle():
    resident = sign_in("owner", "resident")
    manager = sign_in("manager", "manager")
    first = create_ticket(resident)
    second = create_ticket(resident)

    suggestions = manager.get(f"{API}/tickets/{first}/similar")
    assert suggestions.status_code == 200
    assert second in {row["id"] for row in suggestions.json()["data"]}

    grouped = manager.post(f"{API}/incidents", json={
        "title": "Recurring kitchen sink leaks",
        "category": "Plumbing",
        "summary": "Review repeated reports from the same building area.",
        "ticket_ids": [first, second],
    })
    assert grouped.status_code == 201, grouped.text
    incident_id = grouped.json()["data"]["id"]

    detail = manager.get(f"{API}/incidents/{incident_id}")
    assert detail.status_code == 200
    assert {row["id"] for row in detail.json()["data"]["tickets"]} == {first, second}

    # A ticket can belong to only one incident; a second grouping is rejected.
    conflict = manager.post(f"{API}/incidents", json={
        "title": "Duplicate grouping attempt",
        "category": "Plumbing",
        "ticket_ids": [first, second],
    })
    assert conflict.status_code == 409

    updated = manager.patch(f"{API}/incidents/{incident_id}", json={
        "status": "monitoring",
        "summary": "Maintenance team is checking the common line.",
    })
    assert updated.status_code == 200
    for ticket_id in (first, second):
        events = manager.get(f"{API}/tickets/{ticket_id}").json()["data"]["events"]
        assert any(event["event_type"] == "incident_status_changed" for event in events)

    assert resident.get(f"{API}/incidents/{incident_id}").status_code == 403
    assert resident.get(f"{API}/tickets/{first}/similar").status_code == 403
    assert audit_actions(incident_id) == ["incident.create", "incident.update"]



def test_voice_intake_review_conversion_and_recording_access():
    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", files={
        "file": ("sink-leak.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    intake_id = upload.json()["data"]["id"]

    recording = resident.get(f"{API}/voice-intakes/{intake_id}/download")
    assert recording.status_code == 200
    assert recording.content.startswith(b"RIFF")
    assert recording.headers["cache-control"] == "private, no-store"
    assert recording.headers["x-content-type-options"] == "nosniff"
    assert "inline; filename*=UTF-8''sink-leak.wav" in recording.headers["content-disposition"]

    transcript = resident.put(f"{API}/voice-intakes/{intake_id}/transcript", json={
        "transcript": "Water is leaking continuously below the kitchen sink."
    })
    assert transcript.status_code == 200

    created = resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json={
        "title": "Kitchen sink water leak",
        "category": "Plumbing",
        "priority": "P2",
        "location_scope": "flat",
        "location_label": "Kitchen",
    })
    assert created.status_code == 201, created.text
    ticket_id = created.json()["data"]["ticket"]["id"]

    duplicate = resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json={
        "title": "Kitchen sink water leak",
        "category": "Plumbing",
        "priority": "P2",
        "location_scope": "flat",
        "location_label": "Kitchen",
    })
    assert duplicate.status_code == 201, duplicate.text
    assert duplicate.json()["data"]["ticket"]["id"] == ticket_id
    assert duplicate.json()["meta"]["replayed"] is True

    changed_retry = resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json={
        "title": "Kitchen ceiling leak instead",
        "category": "Plumbing",
        "priority": "P2",
        "location_scope": "flat",
        "location_label": "Kitchen",
    })
    assert changed_retry.status_code == 409

    ticket = resident.get(f"{API}/tickets/{ticket_id}")
    assert ticket.status_code == 200
    assert ticket.json()["data"]["ticket"]["source_channel"] == "voice"
    assert "Water is leaking continuously" in ticket.json()["data"]["ticket"]["description"]

    other_resident = sign_in("tenant", "tenant")
    assert other_resident.get(f"{API}/voice-intakes/{intake_id}/download").status_code == 404
    assert sign_in("manager", "manager").get(
        f"{API}/voice-intakes/{intake_id}/download"
    ).status_code == 200



def test_ticket_attachment_upload_download_and_cross_flat_isolation():
    resident = sign_in("owner", "resident")
    ticket_id = create_ticket(resident)
    payload = b"Plumber inspection: the sink trap is cracked."
    uploaded = resident.post(f"{API}/tickets/{ticket_id}/attachments", files={
        "file": ("inspection.txt", payload, "text/plain")
    })
    assert uploaded.status_code == 201, uploaded.text
    attachment_id = uploaded.json()["data"]["id"]
    listed = resident.get(f"{API}/tickets/{ticket_id}/attachments")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["data"]] == [attachment_id]
    downloaded = resident.get(
        f"{API}/tickets/{ticket_id}/attachments/{attachment_id}/download"
    )
    assert downloaded.status_code == 200
    assert downloaded.content == payload
    assert downloaded.headers["cache-control"] == "private, no-store"
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    assert "filename*=UTF-8''inspection.txt" in downloaded.headers["content-disposition"]

    # A different flat cannot enumerate or download evidence from this ticket.
    other_resident = sign_in("tenant", "tenant")
    assert other_resident.get(
        f"{API}/tickets/{ticket_id}/attachments"
    ).json()["data"] == []
    assert other_resident.get(
        f"{API}/tickets/{ticket_id}/attachments/{attachment_id}/download"
    ).status_code == 404

    # Society managers can access evidence for operational review.
    manager = sign_in("manager", "manager")
    manager_download = manager.get(
        f"{API}/tickets/{ticket_id}/attachments/{attachment_id}/download"
    )
    assert manager_download.status_code == 200
    assert manager_download.content == payload
    assert manager_download.headers["cache-control"] == "private, no-store"
    assert manager_download.headers["x-content-type-options"] == "nosniff"


def test_upload_endpoints_reject_mime_spoofing():
    resident = sign_in("owner", "resident")
    voice = resident.post(f"{API}/voice-intakes", files={
        "file": ("fake.wav", b"<html>not audio</html>", "audio/wav")
    })
    assert voice.status_code == 415

    ticket_id = create_ticket(resident)
    evidence = resident.post(f"{API}/tickets/{ticket_id}/attachments", files={
        "file": ("fake.png", b"<html>not an image</html>", "image/png")
    })
    assert evidence.status_code == 415


def test_notification_preferences_are_private_and_filter_in_app_delivery():
    resident = sign_in("owner", "resident")
    other_resident = sign_in("tenant", "tenant")
    manager = sign_in("manager", "manager")
    resident_claims = decode_access_token(resident.cookies["beamline_session"])
    manager_claims = decode_access_token(manager.cookies["beamline_session"])

    defaults = resident.get(f"{API}/notification-preferences")
    assert defaults.status_code == 200
    assert defaults.json()["data"] == {
        "ticket_updates": True, "work_order_updates": True, "sla_escalations": True
    }
    saved = resident.put(f"{API}/notification-preferences", json={
        "ticket_updates": False, "work_order_updates": True, "sla_escalations": False
    })
    assert saved.status_code == 200
    assert saved.json()["data"]["ticket_updates"] is False

    # Another flat has independent defaults and cannot read the resident's settings.
    assert other_resident.get(f"{API}/notification-preferences").json()["data"] == {
        "ticket_updates": True, "work_order_updates": True, "sla_escalations": True
    }
    ticket_id = create_ticket(resident)
    with SessionLocal() as db:
        set_request_context(db, user_id=manager_claims["sub"], society_id=manager_claims["society_id"],
                            role="manager")
        db.execute(text("""
          insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
          values(:sid,cast(:uid as uuid),'Ticket alert','A ticket changed.','ticket','ticket',cast(:tid as uuid)),
                (:sid,cast(:uid as uuid),'Work alert','Work was assigned.','work_order','ticket',cast(:tid as uuid)),
                (:sid,cast(:uid as uuid),'SLA alert','A target was missed.','sla','ticket',cast(:tid as uuid))
        """), {"sid": manager_claims["society_id"], "uid": resident_claims["sub"], "tid": ticket_id})
        db.commit()

    visible = resident.get(f"{API}/notifications").json()["data"]
    titles = {row["title"] for row in visible}
    assert "Ticket alert" not in titles
    assert "SLA alert" not in titles
    assert "Work alert" in titles

    restored = resident.put(f"{API}/notification-preferences", json={
        "ticket_updates": True, "work_order_updates": True, "sla_escalations": True
    })
    assert restored.status_code == 200
    with SessionLocal() as db:
        set_request_context(db, user_id=manager_claims["sub"], society_id=manager_claims["society_id"],
                            role="manager")
        db.execute(text("""
          insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
          values(:sid,cast(:uid as uuid),'Ticket alert restored','Ticket alerts are enabled.',
                 'ticket','ticket',cast(:tid as uuid))
        """), {"sid": manager_claims["society_id"], "uid": resident_claims["sub"], "tid": ticket_id})
        db.commit()
    visible = resident.get(f"{API}/notifications").json()["data"]
    assert any(n["title"] == "Ticket alert restored" for n in visible)
    assert audit_actions(resident_claims["sub"]).count("notification_preferences.update") >= 2


def test_sla_worker_heartbeat_exposes_healthy_and_degraded_cycles(tmp_path, monkeypatch):
    import json
    from app import sla_worker

    heartbeat = tmp_path / "worker" / "heartbeat.json"
    monkeypatch.setattr(sla_worker, "HEARTBEAT_FILE", heartbeat)

    sla_worker.write_worker_heartbeat({
        "societies": 2, "checked_tickets": 8, "new_escalations": 1, "failed_societies": 0
    })
    healthy = json.loads(heartbeat.read_text(encoding="utf-8"))
    assert healthy["status"] == "healthy"
    assert healthy["societies"] == 2
    assert healthy["updated_at"] > 0

    sla_worker.write_worker_heartbeat({
        "societies": 1, "checked_tickets": 3, "new_escalations": 0, "failed_societies": 1
    })
    degraded = json.loads(heartbeat.read_text(encoding="utf-8"))
    assert degraded["status"] == "degraded"
    assert degraded["failed_societies"] == 1


def test_common_area_complaint_is_not_linked_to_reporters_flat():
    resident = sign_in("owner", "resident")
    claims = decode_access_token(resident.cookies["beamline_session"])
    response = resident.post(f"{API}/tickets", json={
        "title": "Lobby light is not working",
        "description": "The main lobby light near the entrance has stopped working.",
        "category": "Electrical",
        "location_scope": "common_area",
        "location_label": "Main lobby",
    })
    assert response.status_code == 201, response.text
    ticket_id = response.json()["data"]["id"]
    assert resident.get(f"{API}/tickets/{ticket_id}").status_code == 200

    with SessionLocal() as db:
        set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                            role="owner", flat_id=claims["flat_id"])
        row = db.execute(text("""
          select location_scope,flat_id::text from tickets where id=cast(:id as uuid)
        """), {"id": ticket_id}).mappings().one()
    assert row["location_scope"] == "common_area"
    assert row["flat_id"] is None


def test_production_uploads_fail_closed_when_clamav_is_unavailable(monkeypatch):
    resident = sign_in("owner", "resident")
    ticket_id = create_ticket(resident)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("BEAMLINE_REQUIRE_MALWARE_SCAN", raising=False)
    monkeypatch.delenv("CLAMAV_HOST", raising=False)

    evidence = resident.post(f"{API}/tickets/{ticket_id}/attachments", files={
        "file": ("inspection.txt", b"Valid UTF-8 inspection notes.", "text/plain")
    })
    assert evidence.status_code == 503
    assert resident.get(f"{API}/tickets/{ticket_id}/attachments").json()["data"] == []

    voice = resident.post(f"{API}/voice-intakes", files={
        "file": ("complaint.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert voice.status_code == 503


def test_ticket_creation_idempotency_replays_same_ticket_and_rejects_payload_changes():
    resident = sign_in("owner", "resident")
    body = {
        "title": "Repeated lift vibration",
        "description": "The lift vibrates strongly each time it travels between floors.",
        "category": "Lift",
        "location_scope": "flat",
        "location_label": "Near apartment entrance",
    }
    headers = {"Idempotency-Key": "resident-ticket-submit-2027-0001"}
    first = resident.post(f"{API}/tickets", json=body, headers=headers)
    assert first.status_code == 201, first.text
    replay = resident.post(f"{API}/tickets", json=body, headers=headers)
    assert replay.status_code == 201, replay.text
    assert replay.json()["data"]["id"] == first.json()["data"]["id"]
    assert replay.json()["data"]["ticket_number"] == first.json()["data"]["ticket_number"]

    changed = {**body, "title": "Lift vibration has stopped"}
    conflict = resident.post(f"{API}/tickets", json=changed, headers=headers)
    assert conflict.status_code == 409
    assert audit_actions(first.json()["data"]["id"]) == ["ticket.create"]

    other_claims = decode_access_token(sign_in("tenant", "tenant").cookies["beamline_session"])
    with SessionLocal() as db:
        set_request_context(db, user_id=other_claims["sub"], society_id=other_claims["society_id"],
                            role="tenant", flat_id=other_claims.get("flat_id"))
        assert db.execute(text("""
          select count(*) from idempotency_keys where idempotency_key=:key
        """), {"key": "resident-ticket-submit-2027-0001"}).scalar_one() == 0

    invalid = resident.post(f"{API}/tickets", json=body, headers={"Idempotency-Key": "bad key"})
    assert invalid.status_code == 422


def test_voice_conversion_retry_reuses_ticket_after_link_step_interruption(monkeypatch):
    from app import voice_intake

    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", files={
        "file": ("leak.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    intake_id = upload.json()["data"]["id"]
    assert resident.put(f"{API}/voice-intakes/{intake_id}/transcript", json={
        "transcript": "Water is leaking continuously below the bathroom sink."
    }).status_code == 200

    payload = {
        "title": "Bathroom sink leak",
        "category": "Plumbing",
        "priority": "P2",
        "location_scope": "flat",
        "location_label": "Bathroom",
    }
    original_create_ticket = voice_intake.create_ticket
    created_ids = []

    def create_then_interrupt(*args, **kwargs):
        result = original_create_ticket(*args, **kwargs)
        created_ids.append(result["data"]["id"])
        raise RuntimeError("simulated interruption after ticket commit")

    monkeypatch.setattr(voice_intake, "create_ticket", create_then_interrupt)
    with pytest.raises(RuntimeError, match="simulated interruption"):
        resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json=payload)

    monkeypatch.setattr(voice_intake, "create_ticket", original_create_ticket)
    retry = resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json=payload)
    assert retry.status_code == 201, retry.text
    ticket_id = retry.json()["data"]["ticket"]["id"]
    assert ticket_id == created_ids[0]
    assert audit_actions(ticket_id).count("ticket.create") == 1
    intake = resident.get(f"{API}/voice-intakes").json()["data"]
    assert next(row for row in intake if row["id"] == intake_id)["ticket_id"] == ticket_id


def test_voice_intake_automatically_transcribes_when_provider_is_configured(monkeypatch):
    from app import voice_intake

    async def fake_transcribe(_data, _filename, _content_type):
        return "Water is leaking from the kitchen ceiling."

    monkeypatch.setattr(voice_intake, "speech_to_text_configured", lambda: True)
    monkeypatch.setattr(voice_intake, "transcribe_audio", fake_transcribe)
    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", data={"consent_to_transcribe": "true"}, files={
        "file": ("ceiling-leak.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    assert upload.json()["data"]["transcription_status"] == "transcribed"
    assert upload.json()["data"]["transcript"] == "Water is leaking from the kitchen ceiling."
    assert upload.json()["data"]["transcription_consent_at"] is not None
    assert "review" in upload.json()["meta"]["transcription"].lower()


def test_voice_intake_falls_back_to_manual_transcription_when_provider_fails(monkeypatch):
    from app import voice_intake
    from app.speech_to_text import SpeechToTextUnavailable

    async def failed_transcribe(_data, _filename, _content_type):
        raise SpeechToTextUnavailable("provider unavailable")

    monkeypatch.setattr(voice_intake, "speech_to_text_configured", lambda: True)
    monkeypatch.setattr(voice_intake, "transcribe_audio", failed_transcribe)
    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", data={"consent_to_transcribe": "true"}, files={
        "file": ("voice-complaint.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    assert upload.json()["data"]["transcription_status"] == "failed"
    assert upload.json()["data"].get("transcript") is None
    assert "manually" in upload.json()["meta"]["transcription"].lower()


def test_voice_transcription_requires_explicit_resident_consent(monkeypatch):
    from app import voice_intake

    def should_not_transcribe(*_args, **_kwargs):
        raise AssertionError("Audio was sent to transcription without resident consent")

    monkeypatch.setattr(voice_intake, "speech_to_text_configured", lambda: True)
    monkeypatch.setattr(voice_intake, "transcribe_audio", should_not_transcribe)
    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", files={
        "file": ("private-recording.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    assert upload.json()["data"]["transcription_status"] == "pending"
    assert upload.json()["data"].get("transcript") is None
    assert upload.json()["data"]["transcription_consent_at"] is None
    assert "not requested" in upload.json()["meta"]["transcription"].lower()


def test_vendors_only_see_and_update_their_own_assigned_work():
    manager = sign_in("manager", "manager")
    vendors = manager.get(f"{API}/operations/assignees").json()["data"]["vendors"]
    assert len(vendors) >= 2
    vendor_one_record = next(v for v in vendors if "Northstar" in v["name"])
    vendor_two_record = next(v for v in vendors if "Apex" in v["name"])
    vendor_one = sign_in("vendor", "vendor")
    vendor_two = sign_in("vendor", "vendor2")

    ticket_one = create_ticket(sign_in("owner", "resident"))
    ticket_two = create_ticket(sign_in("owner", "resident"))
    assigned_one = manager.post(f"{API}/tickets/{ticket_one}/assign", json={
        "vendor_id": vendor_one_record["id"], "instructions": "Inspect and repair the kitchen leak."
    })
    assigned_two = manager.post(f"{API}/tickets/{ticket_two}/assign", json={
        "vendor_id": vendor_two_record["id"], "instructions": "Inspect the lift motor and report findings."
    })
    assert assigned_one.status_code == 201, assigned_one.text
    assert assigned_two.status_code == 201, assigned_two.text
    work_one = assigned_one.json()["data"]["work_order"]["id"]
    work_two = assigned_two.json()["data"]["work_order"]["id"]

    one_work = vendor_one.get(f"{API}/work-orders").json()["data"]
    two_work = vendor_two.get(f"{API}/work-orders").json()["data"]
    assert work_one in {w["id"] for w in one_work}
    assert work_two not in {w["id"] for w in one_work}
    assert work_two in {w["id"] for w in two_work}
    assert work_one not in {w["id"] for w in two_work}

    assert vendor_one.get(f"{API}/tickets/{ticket_one}").status_code == 200
    assert vendor_one.get(f"{API}/tickets/{ticket_two}").status_code == 404
    assert vendor_two.get(f"{API}/tickets/{ticket_two}").status_code == 200
    assert vendor_two.get(f"{API}/tickets/{ticket_one}").status_code == 404

    # Unassigned work orders are hidden by RLS, so the API returns 404 rather than disclosing them.
    assert vendor_one.post(f"{API}/work-orders/{work_two}/respond", json={
        "action": "acknowledge"
    }).status_code == 404
    assert vendor_two.post(f"{API}/work-orders/{work_one}/respond", json={
        "action": "acknowledge"
    }).status_code == 404
    assert vendor_one.post(f"{API}/work-orders/{work_one}/respond", json={
        "action": "acknowledge"
    }).status_code == 200


def test_notification_read_state_is_owned_by_recipient():
    resident = sign_in("owner", "resident")
    manager = sign_in("manager", "manager")
    staff = sign_in("direct_staff", "staff")
    tenant = sign_in("tenant", "tenant")
    ticket_id = create_ticket(resident)
    assert manager.post(f"{API}/tickets/{ticket_id}/transition", json={
        "to_status": "triaged"
    }).status_code == 200
    staff_id = manager.get(f"{API}/operations/assignees").json()["data"]["staff"][0]["id"]
    assigned = manager.post(f"{API}/tickets/{ticket_id}/assign", json={
        "assignee_user_id": staff_id, "instructions": "Inspect the reported kitchen leak."
    })
    assert assigned.status_code == 201, assigned.text
    work_order_id = assigned.json()["data"]["work_order"]["id"]
    assert staff.post(f"{API}/work-orders/{work_order_id}/respond", json={
        "action": "acknowledge"
    }).status_code == 200

    notifications = resident.get(f"{API}/notifications").json()["data"]
    own = next(row for row in notifications if row["entity_id"] == work_order_id)
    assert tenant.post(f"{API}/notifications/{own['id']}/read").status_code == 404
    assert resident.post(f"{API}/notifications/{own['id']}/read").status_code == 200
    updated = resident.get(f"{API}/notifications").json()["data"]
    own_after = next(row for row in updated if row["id"] == own["id"])
    assert own_after["read_at"] is not None


"""End-to-end API tests against the seeded database, through real login and RLS."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.db import SessionLocal, set_request_context
from app.main import app
from app.security import decode_access_token

API = "/api/v1"


def sign_in(role: str, email: str) -> TestClient:
    client = TestClient(app)
    response = client.post(f"{API}/auth/login", json={
        "email": f"{email}@greenwood.demo", "password": "GreenwoodDemo!2026", "role": role})
    assert response.status_code == 200
    return client


def audit_actions(entity_id: str) -> list[str]:
    manager = decode_access_token(sign_in("manager", "manager").cookies["beamline_session"])
    with SessionLocal() as db:
        set_request_context(db, user_id=manager["sub"], society_id=manager["society_id"], role="manager")
        return list(db.execute(text("select action from audit_logs where entity_id=:id order by created_at"),
                               {"id": entity_id}).scalars())


def create_ticket(resident: TestClient) -> str:
    response = resident.post(f"{API}/tickets", json={
        "title": "Kitchen sink leak", "description": "Water leaking under the sink", "category": "Plumbing"})
    assert response.status_code == 201
    return response.json()["data"]["id"]


def test_ticket_list_works_for_every_role_and_is_scoped():
    ticket_id = create_ticket(sign_in("owner", "resident"))
    sees_ticket = {}
    for role, email in [("manager", "manager"), ("secretary", "secretary"), ("treasurer", "treasurer"),
                        ("owner", "resident"), ("tenant", "tenant"), ("vendor", "vendor"), ("direct_staff", "staff")]:
        response = sign_in(role, email).get(f"{API}/tickets")
        assert response.status_code == 200, role
        sees_ticket[role] = ticket_id in {t["id"] for t in response.json()["data"]}
    assert sees_ticket == {"manager": True, "secretary": True, "treasurer": False, "owner": True,
                           "tenant": False, "vendor": False, "direct_staff": False}


def test_ticket_list_status_filter():
    resident = sign_in("owner", "resident")
    ticket_id = create_ticket(resident)
    new = resident.get(f"{API}/tickets", params={"status_filter": "new"}).json()["data"]
    assert ticket_id in {t["id"] for t in new}
    assert {t["status"] for t in new} == {"new"}
    closed = resident.get(f"{API}/tickets", params={"status_filter": "closed"}).json()["data"]
    assert ticket_id not in {t["id"] for t in closed}


def test_complaint_to_resolution_timeline_visibility_and_audit():
    resident, manager, staff = sign_in("owner", "resident"), sign_in("manager", "manager"), sign_in("direct_staff", "staff")
    ticket_id = create_ticket(resident)
    ticket = f"{API}/tickets/{ticket_id}"
    assert manager.post(f"{ticket}/transition", json={
        "to_status": "triaged", "reason": "Flat has unpaid dues", "resident_update": "We are arranging a plumber"}).status_code == 200
    staff_id = manager.get(f"{API}/operations/assignees").json()["data"]["staff"][0]["id"]
    assigned = manager.post(f"{ticket}/assign", json={"assignee_user_id": staff_id, "instructions": "Fix the leak"})
    assert assigned.status_code == 201
    work_order_id = assigned.json()["data"]["work_order"]["id"]

    # The assignee can open the ticket although the reporter's user row is hidden from them.
    detail = staff.get(ticket)
    assert detail.status_code == 200
    assert detail.json()["data"]["ticket"]["reporter_name"] == "Resident"
    assert ticket_id in {t["id"] for t in staff.get(f"{API}/tickets").json()["data"]}

    for body in ({"action": "acknowledge"}, {"action": "start"}, {"action": "complete", "completion_notes": "Washer replaced"}):
        assert staff.post(f"{API}/work-orders/{work_order_id}/respond", json=body).status_code == 200
    updates = [n for n in resident.get(f"{API}/notifications").json()["data"] if n["entity_id"] == work_order_id]
    assert len(updates) == 3
    assert manager.post(f"{API}/work-orders/{work_order_id}/verify").status_code == 200
    assert resident.post(f"{ticket}/transition", json={"to_status": "reopened", "reason": "Still leaking"}).status_code == 200

    events = resident.get(ticket).json()["data"]["events"]
    assert [e["to_status"] for e in events] == [
        "new", "triaged", "assigned", "acknowledged", "in_progress", "resolved_pending_confirmation", "closed", "reopened"]
    assert events[1]["message"] == "We are arranging a plumber"
    assert events[1]["actor_name"] == "Society team"
    assert events[-1]["message"] == "Still leaking"
    assert "unpaid dues" not in resident.get(ticket).text
    assert "unpaid dues" in manager.get(ticket).text
    assert sign_in("tenant", "tenant").get(ticket).status_code == 404

    assert audit_actions(ticket_id) == ["ticket.create", "ticket.transition", "ticket.assign", "ticket.transition"]
    assert audit_actions(work_order_id) == [
        "work_order.acknowledge", "work_order.start", "work_order.complete", "work_order.verify"]


def test_logout_revokes_a_copied_token_and_is_audited():
    resident = sign_in("owner", "resident")
    other_session = sign_in("owner", "resident")
    token = resident.cookies["beamline_session"]
    copied = {"Authorization": f"Bearer {token}"}
    assert TestClient(app).get(f"{API}/auth/me", headers=copied).status_code == 200
    assert resident.post(f"{API}/auth/logout").status_code == 200
    for path in ("/auth/me", "/tickets"):
        assert TestClient(app).get(f"{API}{path}", headers=copied).status_code == 401
    assert resident.post(f"{API}/auth/logout").status_code == 200
    assert TestClient(app).post(f"{API}/auth/logout", headers=copied).status_code == 200
    assert other_session.get(f"{API}/auth/me").status_code == 200
    assert audit_actions(decode_access_token(token)["jti"]) == ["auth.login", "auth.logout"]


def test_rejected_change_is_not_audited():
    resident = sign_in("owner", "resident")
    ticket_id = create_ticket(resident)
    assert resident.post(f"{API}/tickets/{ticket_id}/transition", json={"to_status": "triaged"}).status_code == 403
    assert audit_actions(ticket_id) == ["ticket.create"]


def test_audit_log_is_hidden_from_residents():
    claims = decode_access_token(sign_in("owner", "resident").cookies["beamline_session"])
    with SessionLocal() as db:
        set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"], role="owner", flat_id=claims["flat_id"])
        assert db.execute(text("select count(*) from audit_logs")).scalar_one() == 0


def test_staff_can_only_notify_the_reporter_of_their_own_work():
    manager = sign_in("manager", "manager")
    staff = decode_access_token(sign_in("direct_staff", "staff").cookies["beamline_session"])
    tenant = decode_access_token(sign_in("tenant", "tenant").cookies["beamline_session"])
    ticket_id = create_ticket(sign_in("owner", "resident"))
    assert manager.post(f"{API}/tickets/{ticket_id}/transition", json={"to_status": "triaged"}).status_code == 200
    assert manager.post(f"{API}/tickets/{ticket_id}/assign", json={
        "assignee_user_id": staff["sub"], "instructions": "Fix the leak"}).status_code == 201
    with SessionLocal() as db:
        set_request_context(db, user_id=staff["sub"], society_id=staff["society_id"], role="direct_staff")
        with pytest.raises(ProgrammingError, match="row-level security"):
            db.execute(text("""insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
              values(:sid,:to,'x','x','ticket','ticket',:id)"""),
              {"sid": staff["society_id"], "to": tenant["sub"], "id": ticket_id})


def test_sla_policy_can_be_saved_exactly_as_it_was_loaded():
    manager = sign_in("manager", "manager")
    url = f"{API}/operations/sla-policy"
    original = manager.get(url).json()["data"]
    if original["updated_at"] is None:  # Nothing saved yet, so these are the defaults: Monday to Saturday.
        assert original["business_days"] == [0, 1, 2, 3, 4, 5]
    assert manager.put(url, json={**original, "business_start": "08:30", "business_end": "19:00"}).status_code == 200
    loaded = manager.get(url).json()["data"]
    assert (loaded["business_start"], loaded["business_end"]) == ("08:30:00", "19:00:00")
    saved = manager.put(url, json=loaded)
    assert saved.status_code == 200
    assert saved.json()["data"]["business_start"] == "08:30:00"
    for bad in ("9am", "25:00", "09:00:00:00", ""):
        assert manager.put(url, json={**loaded, "business_start": bad}).status_code == 422
    assert sign_in("owner", "resident").put(url, json=loaded).status_code == 403
    assert manager.put(url, json=original).status_code == 200
    manager_claims = decode_access_token(manager.cookies["beamline_session"])
    policy_audits = audit_actions(manager_claims["society_id"])
    assert policy_audits.count("sla_policy.update") >= 3


def test_sla_worker_escalates_once_without_the_owner_login():
    from app import sla_worker
    from app.auth_db import AuthSessionLocal

    resident, manager = sign_in("owner", "resident"), sign_in("manager", "manager")
    ticket_id = create_ticket(resident)
    claims = decode_access_token(manager.cookies["beamline_session"])
    with SessionLocal() as db:
        set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"], role="manager")
        db.execute(text("update tickets set response_due_at=now()-interval '1 day' where id=:id"), {"id": ticket_id})
        db.commit()
    assert sla_worker.run_cycle()["new_escalations"] >= 1
    assert sla_worker.run_cycle()["new_escalations"] == 0
    alerts = [n for n in manager.get(f"{API}/notifications").json()["data"] if n["entity_id"] == ticket_id]
    assert [n["category"] for n in alerts] == ["sla"]
    assert not hasattr(sla_worker, "discovery_engine")
    for statement in ("select count(*) from tickets", "update societies set name=name"):
        with AuthSessionLocal() as db, pytest.raises(ProgrammingError, match="permission denied"):
            db.execute(text(statement))



def test_manager_can_group_repeat_tickets_and_audit_incident_lifecycle():
    resident = sign_in("owner", "resident")
    manager = sign_in("manager", "manager")
    first = create_ticket(resident)
    second = create_ticket(resident)

    suggestions = manager.get(f"{API}/tickets/{first}/similar")
    assert suggestions.status_code == 200
    assert second in {row["id"] for row in suggestions.json()["data"]}

    grouped = manager.post(f"{API}/incidents", json={
        "title": "Recurring kitchen sink leaks",
        "category": "Plumbing",
        "summary": "Review repeated reports from the same building area.",
        "ticket_ids": [first, second],
    })
    assert grouped.status_code == 201, grouped.text
    incident_id = grouped.json()["data"]["id"]

    detail = manager.get(f"{API}/incidents/{incident_id}")
    assert detail.status_code == 200
    assert {row["id"] for row in detail.json()["data"]["tickets"]} == {first, second}

    # A ticket can belong to only one incident; a second grouping is rejected.
    conflict = manager.post(f"{API}/incidents", json={
        "title": "Duplicate grouping attempt",
        "category": "Plumbing",
        "ticket_ids": [first, second],
    })
    assert conflict.status_code == 409

    updated = manager.patch(f"{API}/incidents/{incident_id}", json={
        "status": "monitoring",
        "summary": "Maintenance team is checking the common line.",
    })
    assert updated.status_code == 200
    for ticket_id in (first, second):
        events = manager.get(f"{API}/tickets/{ticket_id}").json()["data"]["events"]
        assert any(event["event_type"] == "incident_status_changed" for event in events)

    assert resident.get(f"{API}/incidents/{incident_id}").status_code == 403
    assert resident.get(f"{API}/tickets/{first}/similar").status_code == 403
    assert audit_actions(incident_id) == ["incident.create", "incident.update"]



def test_voice_intake_review_conversion_and_recording_access():
    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", files={
        "file": ("sink-leak.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    intake_id = upload.json()["data"]["id"]

    recording = resident.get(f"{API}/voice-intakes/{intake_id}/download")
    assert recording.status_code == 200
    assert recording.content.startswith(b"RIFF")
    assert recording.headers["cache-control"] == "private, no-store"
    assert recording.headers["x-content-type-options"] == "nosniff"
    assert "filename*=UTF-8''sink-leak.wav" in recording.headers["content-disposition"]

    transcript = resident.put(f"{API}/voice-intakes/{intake_id}/transcript", json={
        "transcript": "Water is leaking continuously below the kitchen sink."
    })
    assert transcript.status_code == 200

    created = resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json={
        "title": "Kitchen sink water leak",
        "category": "Plumbing",
        "priority": "P2",
        "location_scope": "flat",
        "location_label": "Kitchen",
    })
    assert created.status_code == 201, created.text
    ticket_id = created.json()["data"]["ticket"]["id"]

    duplicate = resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json={
        "title": "Kitchen sink water leak",
        "category": "Plumbing",
        "priority": "P2",
        "location_scope": "flat",
        "location_label": "Kitchen",
    })
    assert duplicate.status_code == 201, duplicate.text
    assert duplicate.json()["data"]["ticket"]["id"] == ticket_id
    assert duplicate.json()["meta"]["replayed"] is True

    changed_retry = resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json={
        "title": "Kitchen ceiling leak instead",
        "category": "Plumbing",
        "priority": "P2",
        "location_scope": "flat",
        "location_label": "Kitchen",
    })
    assert changed_retry.status_code == 409

    ticket = resident.get(f"{API}/tickets/{ticket_id}")
    assert ticket.status_code == 200
    assert ticket.json()["data"]["ticket"]["source_channel"] == "voice"
    assert "Water is leaking continuously" in ticket.json()["data"]["ticket"]["description"]

    other_resident = sign_in("tenant", "tenant")
    assert other_resident.get(f"{API}/voice-intakes/{intake_id}/download").status_code == 404
    assert sign_in("manager", "manager").get(
        f"{API}/voice-intakes/{intake_id}/download"
    ).status_code == 200



def test_ticket_attachment_upload_download_and_cross_flat_isolation():
    resident = sign_in("owner", "resident")
    ticket_id = create_ticket(resident)
    payload = b"Plumber inspection: the sink trap is cracked."
    uploaded = resident.post(f"{API}/tickets/{ticket_id}/attachments", files={
        "file": ("inspection.txt", payload, "text/plain")
    })
    assert uploaded.status_code == 201, uploaded.text
    attachment_id = uploaded.json()["data"]["id"]
    listed = resident.get(f"{API}/tickets/{ticket_id}/attachments")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["data"]] == [attachment_id]
    downloaded = resident.get(
        f"{API}/tickets/{ticket_id}/attachments/{attachment_id}/download"
    )
    assert downloaded.status_code == 200
    assert downloaded.content == payload
    assert downloaded.headers["cache-control"] == "private, no-store"
    assert downloaded.headers["x-content-type-options"] == "nosniff"
    assert "filename*=UTF-8''inspection.txt" in downloaded.headers["content-disposition"]

    # A different flat cannot enumerate or download evidence from this ticket.
    other_resident = sign_in("tenant", "tenant")
    assert other_resident.get(
        f"{API}/tickets/{ticket_id}/attachments"
    ).json()["data"] == []
    assert other_resident.get(
        f"{API}/tickets/{ticket_id}/attachments/{attachment_id}/download"
    ).status_code == 404

    # Society managers can access evidence for operational review.
    manager = sign_in("manager", "manager")
    manager_download = manager.get(
        f"{API}/tickets/{ticket_id}/attachments/{attachment_id}/download"
    )
    assert manager_download.status_code == 200
    assert manager_download.content == payload
    assert manager_download.headers["cache-control"] == "private, no-store"
    assert manager_download.headers["x-content-type-options"] == "nosniff"


def test_upload_endpoints_reject_mime_spoofing():
    resident = sign_in("owner", "resident")
    voice = resident.post(f"{API}/voice-intakes", files={
        "file": ("fake.wav", b"<html>not audio</html>", "audio/wav")
    })
    assert voice.status_code == 415

    ticket_id = create_ticket(resident)
    evidence = resident.post(f"{API}/tickets/{ticket_id}/attachments", files={
        "file": ("fake.png", b"<html>not an image</html>", "image/png")
    })
    assert evidence.status_code == 415


def test_notification_preferences_are_private_and_filter_in_app_delivery():
    resident = sign_in("owner", "resident")
    other_resident = sign_in("tenant", "tenant")
    manager = sign_in("manager", "manager")
    resident_claims = decode_access_token(resident.cookies["beamline_session"])
    manager_claims = decode_access_token(manager.cookies["beamline_session"])

    defaults = resident.get(f"{API}/notification-preferences")
    assert defaults.status_code == 200
    assert defaults.json()["data"] == {
        "ticket_updates": True, "work_order_updates": True, "sla_escalations": True
    }
    saved = resident.put(f"{API}/notification-preferences", json={
        "ticket_updates": False, "work_order_updates": True, "sla_escalations": False
    })
    assert saved.status_code == 200
    assert saved.json()["data"]["ticket_updates"] is False

    # Another flat has independent defaults and cannot read the resident's settings.
    assert other_resident.get(f"{API}/notification-preferences").json()["data"] == {
        "ticket_updates": True, "work_order_updates": True, "sla_escalations": True
    }
    ticket_id = create_ticket(resident)
    with SessionLocal() as db:
        set_request_context(db, user_id=manager_claims["sub"], society_id=manager_claims["society_id"],
                            role="manager")
        db.execute(text("""
          insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
          values(:sid,cast(:uid as uuid),'Ticket alert','A ticket changed.','ticket','ticket',cast(:tid as uuid)),
                (:sid,cast(:uid as uuid),'Work alert','Work was assigned.','work_order','ticket',cast(:tid as uuid)),
                (:sid,cast(:uid as uuid),'SLA alert','A target was missed.','sla','ticket',cast(:tid as uuid))
        """), {"sid": manager_claims["society_id"], "uid": resident_claims["sub"], "tid": ticket_id})
        db.commit()

    visible = resident.get(f"{API}/notifications").json()["data"]
    titles = {row["title"] for row in visible}
    assert "Ticket alert" not in titles
    assert "SLA alert" not in titles
    assert "Work alert" in titles

    restored = resident.put(f"{API}/notification-preferences", json={
        "ticket_updates": True, "work_order_updates": True, "sla_escalations": True
    })
    assert restored.status_code == 200
    with SessionLocal() as db:
        set_request_context(db, user_id=manager_claims["sub"], society_id=manager_claims["society_id"],
                            role="manager")
        db.execute(text("""
          insert into notifications(society_id,recipient_user_id,title,body,category,entity_type,entity_id)
          values(:sid,cast(:uid as uuid),'Ticket alert restored','Ticket alerts are enabled.',
                 'ticket','ticket',cast(:tid as uuid))
        """), {"sid": manager_claims["society_id"], "uid": resident_claims["sub"], "tid": ticket_id})
        db.commit()
    visible = resident.get(f"{API}/notifications").json()["data"]
    assert any(n["title"] == "Ticket alert restored" for n in visible)
    assert audit_actions(resident_claims["sub"]).count("notification_preferences.update") >= 2


def test_sla_worker_heartbeat_exposes_healthy_and_degraded_cycles(tmp_path, monkeypatch):
    import json
    from app import sla_worker

    heartbeat = tmp_path / "worker" / "heartbeat.json"
    monkeypatch.setattr(sla_worker, "HEARTBEAT_FILE", heartbeat)

    sla_worker.write_worker_heartbeat({
        "societies": 2, "checked_tickets": 8, "new_escalations": 1, "failed_societies": 0
    })
    healthy = json.loads(heartbeat.read_text(encoding="utf-8"))
    assert healthy["status"] == "healthy"
    assert healthy["societies"] == 2
    assert healthy["updated_at"] > 0

    sla_worker.write_worker_heartbeat({
        "societies": 1, "checked_tickets": 3, "new_escalations": 0, "failed_societies": 1
    })
    degraded = json.loads(heartbeat.read_text(encoding="utf-8"))
    assert degraded["status"] == "degraded"
    assert degraded["failed_societies"] == 1


def test_common_area_complaint_is_not_linked_to_reporters_flat():
    resident = sign_in("owner", "resident")
    claims = decode_access_token(resident.cookies["beamline_session"])
    response = resident.post(f"{API}/tickets", json={
        "title": "Lobby light is not working",
        "description": "The main lobby light near the entrance has stopped working.",
        "category": "Electrical",
        "location_scope": "common_area",
        "location_label": "Main lobby",
    })
    assert response.status_code == 201, response.text
    ticket_id = response.json()["data"]["id"]
    assert resident.get(f"{API}/tickets/{ticket_id}").status_code == 200

    with SessionLocal() as db:
        set_request_context(db, user_id=claims["sub"], society_id=claims["society_id"],
                            role="owner", flat_id=claims["flat_id"])
        row = db.execute(text("""
          select location_scope,flat_id::text from tickets where id=cast(:id as uuid)
        """), {"id": ticket_id}).mappings().one()
    assert row["location_scope"] == "common_area"
    assert row["flat_id"] is None


def test_production_uploads_fail_closed_when_clamav_is_unavailable(monkeypatch):
    resident = sign_in("owner", "resident")
    ticket_id = create_ticket(resident)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("BEAMLINE_REQUIRE_MALWARE_SCAN", raising=False)
    monkeypatch.delenv("CLAMAV_HOST", raising=False)

    evidence = resident.post(f"{API}/tickets/{ticket_id}/attachments", files={
        "file": ("inspection.txt", b"Valid UTF-8 inspection notes.", "text/plain")
    })
    assert evidence.status_code == 503
    assert resident.get(f"{API}/tickets/{ticket_id}/attachments").json()["data"] == []

    voice = resident.post(f"{API}/voice-intakes", files={
        "file": ("complaint.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert voice.status_code == 503


def test_ticket_creation_idempotency_replays_same_ticket_and_rejects_payload_changes():
    resident = sign_in("owner", "resident")
    body = {
        "title": "Repeated lift vibration",
        "description": "The lift vibrates strongly each time it travels between floors.",
        "category": "Lift",
        "location_scope": "flat",
        "location_label": "Near apartment entrance",
    }
    headers = {"Idempotency-Key": "resident-ticket-submit-2027-0001"}
    first = resident.post(f"{API}/tickets", json=body, headers=headers)
    assert first.status_code == 201, first.text
    replay = resident.post(f"{API}/tickets", json=body, headers=headers)
    assert replay.status_code == 201, replay.text
    assert replay.json()["data"]["id"] == first.json()["data"]["id"]
    assert replay.json()["data"]["ticket_number"] == first.json()["data"]["ticket_number"]

    changed = {**body, "title": "Lift vibration has stopped"}
    conflict = resident.post(f"{API}/tickets", json=changed, headers=headers)
    assert conflict.status_code == 409
    assert audit_actions(first.json()["data"]["id"]) == ["ticket.create"]

    other_claims = decode_access_token(sign_in("tenant", "tenant").cookies["beamline_session"])
    with SessionLocal() as db:
        set_request_context(db, user_id=other_claims["sub"], society_id=other_claims["society_id"],
                            role="tenant", flat_id=other_claims.get("flat_id"))
        assert db.execute(text("""
          select count(*) from idempotency_keys where idempotency_key=:key
        """), {"key": "resident-ticket-submit-2027-0001"}).scalar_one() == 0

    invalid = resident.post(f"{API}/tickets", json=body, headers={"Idempotency-Key": "bad key"})
    assert invalid.status_code == 422


def test_voice_conversion_retry_reuses_ticket_after_link_step_interruption(monkeypatch):
    from app import voice_intake

    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", files={
        "file": ("leak.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    intake_id = upload.json()["data"]["id"]
    assert resident.put(f"{API}/voice-intakes/{intake_id}/transcript", json={
        "transcript": "Water is leaking continuously below the bathroom sink."
    }).status_code == 200

    payload = {
        "title": "Bathroom sink leak",
        "category": "Plumbing",
        "priority": "P2",
        "location_scope": "flat",
        "location_label": "Bathroom",
    }
    original_create_ticket = voice_intake.create_ticket
    created_ids = []

    def create_then_interrupt(*args, **kwargs):
        result = original_create_ticket(*args, **kwargs)
        created_ids.append(result["data"]["id"])
        raise RuntimeError("simulated interruption after ticket commit")

    monkeypatch.setattr(voice_intake, "create_ticket", create_then_interrupt)
    with pytest.raises(RuntimeError, match="simulated interruption"):
        resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json=payload)

    monkeypatch.setattr(voice_intake, "create_ticket", original_create_ticket)
    retry = resident.post(f"{API}/voice-intakes/{intake_id}/ticket", json=payload)
    assert retry.status_code == 201, retry.text
    ticket_id = retry.json()["data"]["ticket"]["id"]
    assert ticket_id == created_ids[0]
    assert audit_actions(ticket_id).count("ticket.create") == 1
    intake = resident.get(f"{API}/voice-intakes").json()["data"]
    assert next(row for row in intake if row["id"] == intake_id)["ticket_id"] == ticket_id


def test_voice_intake_automatically_transcribes_when_provider_is_configured(monkeypatch):
    from app import voice_intake

    async def fake_transcribe(_data, _filename, _content_type):
        return "Water is leaking from the kitchen ceiling."

    monkeypatch.setattr(voice_intake, "speech_to_text_configured", lambda: True)
    monkeypatch.setattr(voice_intake, "transcribe_audio", fake_transcribe)
    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", data={"consent_to_transcribe": "true"}, files={
        "file": ("ceiling-leak.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    assert upload.json()["data"]["transcription_status"] == "transcribed"
    assert upload.json()["data"]["transcript"] == "Water is leaking from the kitchen ceiling."
    assert upload.json()["data"]["transcription_consent_at"] is not None
    assert "review" in upload.json()["meta"]["transcription"].lower()


def test_voice_intake_falls_back_to_manual_transcription_when_provider_fails(monkeypatch):
    from app import voice_intake
    from app.speech_to_text import SpeechToTextUnavailable

    async def failed_transcribe(_data, _filename, _content_type):
        raise SpeechToTextUnavailable("provider unavailable")

    monkeypatch.setattr(voice_intake, "speech_to_text_configured", lambda: True)
    monkeypatch.setattr(voice_intake, "transcribe_audio", failed_transcribe)
    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", data={"consent_to_transcribe": "true"}, files={
        "file": ("voice-complaint.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    assert upload.json()["data"]["transcription_status"] == "failed"
    assert upload.json()["data"].get("transcript") is None
    assert "manually" in upload.json()["meta"]["transcription"].lower()


def test_voice_transcription_requires_explicit_resident_consent(monkeypatch):
    from app import voice_intake

    def should_not_transcribe(*_args, **_kwargs):
        raise AssertionError("Audio was sent to transcription without resident consent")

    monkeypatch.setattr(voice_intake, "speech_to_text_configured", lambda: True)
    monkeypatch.setattr(voice_intake, "transcribe_audio", should_not_transcribe)
    resident = sign_in("owner", "resident")
    upload = resident.post(f"{API}/voice-intakes", files={
        "file": ("private-recording.wav", b"RIFFxxxxWAVE" + b"audio payload", "audio/wav")
    })
    assert upload.status_code == 201, upload.text
    assert upload.json()["data"]["transcription_status"] == "pending"
    assert upload.json()["data"].get("transcript") is None
    assert upload.json()["data"]["transcription_consent_at"] is None
    assert "not requested" in upload.json()["meta"]["transcription"].lower()


def test_vendors_only_see_and_update_their_own_assigned_work():
    manager = sign_in("manager", "manager")
    vendors = manager.get(f"{API}/operations/assignees").json()["data"]["vendors"]
    assert len(vendors) >= 2
    vendor_one_record = next(v for v in vendors if "Northstar" in v["name"])
    vendor_two_record = next(v for v in vendors if "Apex" in v["name"])
    vendor_one = sign_in("vendor", "vendor")
    vendor_two = sign_in("vendor", "vendor2")

    ticket_one = create_ticket(sign_in("owner", "resident"))
    ticket_two = create_ticket(sign_in("owner", "resident"))
    assigned_one = manager.post(f"{API}/tickets/{ticket_one}/assign", json={
        "vendor_id": vendor_one_record["id"], "instructions": "Inspect and repair the kitchen leak."
    })
    assigned_two = manager.post(f"{API}/tickets/{ticket_two}/assign", json={
        "vendor_id": vendor_two_record["id"], "instructions": "Inspect the lift motor and report findings."
    })
    assert assigned_one.status_code == 201, assigned_one.text
    assert assigned_two.status_code == 201, assigned_two.text
    work_one = assigned_one.json()["data"]["work_order"]["id"]
    work_two = assigned_two.json()["data"]["work_order"]["id"]

    one_work = vendor_one.get(f"{API}/work-orders").json()["data"]
    two_work = vendor_two.get(f"{API}/work-orders").json()["data"]
    assert work_one in {w["id"] for w in one_work}
    assert work_two not in {w["id"] for w in one_work}
    assert work_two in {w["id"] for w in two_work}
    assert work_one not in {w["id"] for w in two_work}

    assert vendor_one.get(f"{API}/tickets/{ticket_one}").status_code == 200
    assert vendor_one.get(f"{API}/tickets/{ticket_two}").status_code == 404
    assert vendor_two.get(f"{API}/tickets/{ticket_two}").status_code == 200
    assert vendor_two.get(f"{API}/tickets/{ticket_one}").status_code == 404

    # Unassigned work orders are hidden by RLS, so the API returns 404 rather than disclosing them.
    assert vendor_one.post(f"{API}/work-orders/{work_two}/respond", json={
        "action": "acknowledge"
    }).status_code == 404
    assert vendor_two.post(f"{API}/work-orders/{work_one}/respond", json={
        "action": "acknowledge"
    }).status_code == 404
    assert vendor_one.post(f"{API}/work-orders/{work_one}/respond", json={
        "action": "acknowledge"
    }).status_code == 200


def test_file_retention_worker_removes_due_binaries_and_keeps_audit_metadata(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4
    from app import retention_worker

    resident = sign_in("owner", "resident")
    manager = sign_in("manager", "manager")
    resident_claims = decode_access_token(resident.cookies["beamline_session"])
    manager_claims = decode_access_token(manager.cookies["beamline_session"])
    ticket_id = create_ticket(resident)
    attachment_id = str(uuid4())
    voice_intake_id = str(uuid4())
    attachment_key = uuid4().hex
    voice_key = uuid4().hex
    expired_at = datetime.now(timezone.utc) - timedelta(days=1)

    with SessionLocal() as db:
        set_request_context(db, user_id=manager_claims["sub"], society_id=manager_claims["society_id"],
                            role="manager")
        db.execute(text("""
          insert into ticket_attachments(
            id,society_id,ticket_id,uploaded_by,original_filename,content_type,byte_size,
            sha256_hex,storage_key,retention_until
          ) values (
            cast(:id as uuid),cast(:sid as uuid),cast(:ticket as uuid),cast(:uid as uuid),
            'old-evidence.txt','text/plain',12,repeat('a',64),:key,:expires
          )
        """), {
            "id":attachment_id,"sid":manager_claims["society_id"],"ticket":ticket_id,
            "uid":manager_claims["sub"],"key":attachment_key,"expires":expired_at,
        })
        db.commit()

    with SessionLocal() as db:
        set_request_context(db, user_id=resident_claims["sub"], society_id=resident_claims["society_id"],
                            role="owner", flat_id=resident_claims.get("flat_id"))
        db.execute(text("""
          insert into voice_intakes(
            id,society_id,submitted_by,storage_key,original_filename,content_type,byte_size,
            sha256_hex,retention_until
          ) values (
            cast(:id as uuid),cast(:sid as uuid),cast(:uid as uuid),:key,
            'old-voice.wav','audio/wav',16,repeat('b',64),:expires
          )
        """), {
            "id":voice_intake_id,"sid":resident_claims["society_id"],"uid":resident_claims["sub"],
            "key":voice_key,"expires":expired_at,
        })
        db.commit()

    deleted = []
    monkeypatch.setattr(retention_worker, "delete_object",
                        lambda namespace, key: deleted.append((namespace, key)))
    result = retention_worker.process_society(manager_claims["society_id"], manager_claims["sub"])
    assert result == {"checked": 2, "deleted": 2, "failed": 0}
    assert set(deleted) == {("tickets", attachment_key), ("voice", voice_key)}

    with SessionLocal() as db:
        set_request_context(db, user_id=manager_claims["sub"], society_id=manager_claims["society_id"],
                            role="manager")
        attachment = db.execute(text("""
          select content_deleted_at from ticket_attachments where id=cast(:id as uuid)
        """), {"id":attachment_id}).scalar_one()
        voice = db.execute(text("""
          select content_deleted_at from voice_intakes where id=cast(:id as uuid)
        """), {"id":voice_intake_id}).scalar_one()
        events = db.execute(text("""
          select file_kind from file_retention_events where file_id in (cast(:a as uuid),cast(:v as uuid))
        """), {"a":attachment_id,"v":voice_intake_id}).scalars().all()
    assert attachment is not None
    assert voice is not None
    assert sorted(events) == ["ticket_attachment", "voice_recording"]

    assert resident.get(
        f"{API}/tickets/{ticket_id}/attachments/{attachment_id}/download"
    ).status_code == 410
    assert resident.get(f"{API}/voice-intakes/{voice_intake_id}/download").status_code == 410
