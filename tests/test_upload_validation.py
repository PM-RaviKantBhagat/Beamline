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
