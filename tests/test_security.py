from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.security import create_access_token, decode_access_token, hash_password, verify_password


def test_password_hash_round_trip():
    hashed = hash_password("a-long-demo-password")
    assert hashed != "a-long-demo-password"
    assert verify_password("a-long-demo-password", hashed)
    assert not verify_password("incorrect-password", hashed)


def test_access_token_contains_verified_context():
    token = create_access_token(
        user_id="00000000-0000-0000-0000-000000000001",
        society_id="00000000-0000-0000-0000-000000000002",
        role="manager",
    )
    claims = decode_access_token(token)
    assert claims["role"] == "manager"
    assert claims["society_id"] == "00000000-0000-0000-0000-000000000002"


def test_invalid_token_is_rejected():
    with pytest.raises(HTTPException) as exc:
        decode_access_token("not-a-valid-token")
    assert exc.value.status_code == 401
