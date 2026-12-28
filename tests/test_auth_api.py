from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_login_uses_http_only_cookie_and_revalidates_membership():
    response = client.post("/api/v1/auth/login", json={
        "email": "manager@greenwood.demo",
        "password": "GreenwoodDemo!2026",
        "role": "manager",
    })
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "manager"
    assert "access_token" not in response.json()
    cookie = response.headers.get("set-cookie", "")
    assert "beamline_session=" in cookie
    assert "httponly" in cookie.lower()

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["role"] == "manager"


def test_login_rejects_wrong_selected_role():
    response = client.post("/api/v1/auth/login", json={
        "email": "manager@greenwood.demo",
        "password": "GreenwoodDemo!2026",
        "role": "vendor",
    })
    assert response.status_code == 401


def test_logout_revokes_browser_cookie():
    login_response = client.post("/api/v1/auth/login", json={
        "email": "manager@greenwood.demo",
        "password": "GreenwoodDemo!2026",
        "role": "manager",
    })
    assert login_response.status_code == 200
    logout_response = client.post("/api/v1/auth/logout")
    assert logout_response.status_code == 200
    me_response = client.get("/api/v1/auth/me")
    assert me_response.status_code == 401


def test_resident_overview_does_not_expose_society_flat_total():
    response = client.post("/api/v1/auth/login", json={
        "email": "resident@greenwood.demo",
        "password": "GreenwoodDemo!2026",
        "role": "owner",
    })
    assert response.status_code == 200
    overview = client.get("/api/v1/society/overview")
    assert overview.status_code == 200
    assert overview.json()["data"]["flat_count"] is None
