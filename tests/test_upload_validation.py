from app.attachments import matches_file_signature
from app.voice_intake import matches_audio_signature


def test_attachment_signatures_accept_matching_headers():
    assert matches_file_signature("image/jpeg", b"\xff\xd8\xffpayload")
    assert matches_file_signature("image/png", b"\x89PNG\r\n\x1a\npayload")
    assert matches_file_signature("image/webp", b"RIFFxxxxWEBPpayload")
    assert matches_file_signature("application/pdf", b"%PDF-1.7 payload")
    assert matches_file_signature("text/plain", b"plain UTF-8 evidence")


def test_attachment_signatures_reject_mime_spoofing():
    assert not matches_file_signature("image/png", b"<html>not a png</html>")
    assert not matches_file_signature("application/pdf", b"not a pdf")
    assert not matches_file_signature("text/plain", b"bad\x00binary")


def test_audio_signatures_accept_supported_containers():
    assert matches_audio_signature("audio/wav", b"RIFFxxxxWAVEpayload")
    assert matches_audio_signature("audio/webm", b"\x1a\x45\xdf\xa3payload")
    assert matches_audio_signature("audio/ogg", b"OggSpayload")
    assert matches_audio_signature("audio/flac", b"fLaCpayload")
    assert matches_audio_signature("audio/mp4", b"\x00\x00\x00\x18ftypM4A ")
    assert matches_audio_signature("audio/mpeg", b"ID3payload")
    assert matches_audio_signature("audio/aac", b"\xff\xf1payload")


def test_audio_signatures_reject_non_audio_content():
    assert not matches_audio_signature("audio/wav", b"RIFFxxxxWEBP")
    assert not matches_audio_signature("audio/webm", b"<html>not audio</html>")
    assert not matches_audio_signature("audio/mpeg", b"not audio")


def test_private_object_storage_local_backend_round_trip(tmp_path, monkeypatch):
    from app import object_storage

    monkeypatch.setenv("BEAMLINE_STORAGE_BACKEND", "local")
    monkeypatch.setattr(object_storage, "ROOT", tmp_path)
    payload = b"private society evidence"
    object_storage.store_object("tickets", "a" * 32, payload, "text/plain")
    assert object_storage.load_object("tickets", "a" * 32) == payload
    object_storage.delete_object("tickets", "a" * 32)
    assert object_storage.load_object("tickets", "a" * 32) is None


def test_private_object_storage_rejects_path_traversal():
    import pytest
    from app.object_storage import load_object

    with pytest.raises(ValueError, match="Invalid storage namespace"):
        load_object("../secrets", "a" * 32)
    with pytest.raises(ValueError, match="Invalid storage key"):
        load_object("tickets", "../secrets")


def test_private_object_storage_s3_backend_uses_private_server_side_encrypted_objects(monkeypatch):
    import io
    import sys
    from types import SimpleNamespace
    from app import object_storage

    captured = {}
    class FakeClient:
        def put_object(self, **kwargs):
            captured["put"] = kwargs
        def get_object(self, **kwargs):
            captured["get"] = kwargs
            return {"Body": io.BytesIO(b"shared evidence")}
        def delete_object(self, **kwargs):
            captured["delete"] = kwargs

    fake_client = FakeClient()
    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=lambda *args, **kwargs: fake_client))
    monkeypatch.setenv("BEAMLINE_STORAGE_BACKEND", "s3")
    monkeypatch.setenv("BEAMLINE_S3_BUCKET", "beamline-private-test")
    monkeypatch.setenv("BEAMLINE_S3_PREFIX", "private")
    object_storage._s3_client.cache_clear()
    try:
        object_storage.store_object("tickets", "b" * 32, b"shared evidence", "text/plain")
        assert captured["put"]["Key"] == "private/tickets/" + "b" * 32
        assert captured["put"]["ServerSideEncryption"] == "AES256"
        assert captured["put"]["CacheControl"] == "private, no-store"
        assert object_storage.load_object("tickets", "b" * 32) == b"shared evidence"
        object_storage.delete_object("tickets", "b" * 32)
        assert captured["delete"]["Bucket"] == "beamline-private-test"
    finally:
        object_storage._s3_client.cache_clear()


def test_malware_scanner_is_optional_in_development_but_required_in_production(monkeypatch):
    from app.malware import MalwareScannerUnavailable, scan_upload
    import pytest

    monkeypatch.delenv("CLAMAV_HOST", raising=False)
    monkeypatch.delenv("BEAMLINE_REQUIRE_MALWARE_SCAN", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    assert scan_upload(b"local test file") == "not_scanned"

    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(MalwareScannerUnavailable, match="required"):
        scan_upload(b"production upload")


def test_malware_scanner_accepts_clean_and_rejects_infected_results(monkeypatch):
    import pytest
    from app import malware

    class FakeClamAV:
        def __init__(self, response):
            self.response = response
            self.sent = bytearray()
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return False
        def settimeout(self, _timeout):
            pass
        def sendall(self, chunk):
            self.sent.extend(chunk)
        def recv(self, _size):
            return self.response

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("BEAMLINE_REQUIRE_MALWARE_SCAN", "true")
    monkeypatch.setenv("CLAMAV_HOST", "clamav.test")
    monkeypatch.setenv("CLAMAV_PORT", "3310")

    clean_client = FakeClamAV(b"stream: OK\0")
    monkeypatch.setattr(malware.socket, "create_connection", lambda *_a, **_k: clean_client)
    assert malware.scan_upload(b"safe content") == "clean"
    assert clean_client.sent.startswith(b"zINSTREAM\0")
    assert clean_client.sent.endswith(b"\0\0\0\0")

    infected_client = FakeClamAV(b"stream: Eicar-Test-Signature FOUND\0")
    monkeypatch.setattr(malware.socket, "create_connection", lambda *_a, **_k: infected_client)
    with pytest.raises(malware.MalwareDetected):
        malware.scan_upload(b"infected content")


def test_speech_to_text_normalizes_only_provider_supported_file_extensions():
    import pytest
    from app.speech_to_text import SpeechToTextUnavailable, provider_filename

    assert provider_filename("recording", "audio/wav") == "recording.wav"
    assert provider_filename("complaint.wav", "audio/wav") == "complaint.wav"
    with pytest.raises(SpeechToTextUnavailable, match="not supported"):
        provider_filename("voice.aac", "audio/aac")
    with pytest.raises(SpeechToTextUnavailable, match="not supported"):
        provider_filename("voice-recording", "audio/aac")


def test_retention_deadline_is_opt_in_and_validated(monkeypatch):
    from datetime import datetime, timedelta, timezone
    import pytest
    from app.retention_policy import RetentionConfigurationError, retention_deadline

    monkeypatch.delenv("BEAMLINE_ATTACHMENT_RETENTION_DAYS", raising=False)
    assert retention_deadline("BEAMLINE_ATTACHMENT_RETENTION_DAYS") is None

    monkeypatch.setenv("BEAMLINE_ATTACHMENT_RETENTION_DAYS", "30")
    now = datetime(2027, 1, 2, tzinfo=timezone.utc)
    assert retention_deadline("BEAMLINE_ATTACHMENT_RETENTION_DAYS", now=now) == now + timedelta(days=30)

    monkeypatch.setenv("BEAMLINE_ATTACHMENT_RETENTION_DAYS", "0")
    with pytest.raises(RetentionConfigurationError):
        retention_deadline("BEAMLINE_ATTACHMENT_RETENTION_DAYS")

    monkeypatch.setenv("BEAMLINE_ATTACHMENT_RETENTION_DAYS", "thirty")
    with pytest.raises(RetentionConfigurationError):
        retention_deadline("BEAMLINE_ATTACHMENT_RETENTION_DAYS")
