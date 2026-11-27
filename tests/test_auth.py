"""Authentication: sign-in, sign-out, the route guard and the security headers."""

from __future__ import annotations

import json

from .conftest import DEMO_EMAIL, DEMO_PASSWORD


def test_health_endpoint_answers(client):
    status, body, _ = client.get("/health")
    assert status == 200
    assert "ok" in body


def test_sign_in_page_renders_demo_credentials(client):
    status, body, _ = client.get("/login")
    assert status == 200
    assert "cenius@cenius.ai" in body
    assert "cenius" in body
    assert 'name="email"' in body
    assert 'name="password"' in body


def test_login_with_demo_credentials_sets_httponly_cookie(client):
    status, body, headers = client.login()
    assert status == 200
    payload = json.loads(body)
    assert payload["user"]["email"] == DEMO_EMAIL
    assert payload["redirect"] == "/dashboard"
    set_cookie = headers.get("Set-Cookie", "")
    assert "kafkalens_session=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "SameSite=Lax" in set_cookie.replace("samesite", "SameSite")


def test_login_with_wrong_password_is_a_single_generic_error(client):
    status, body, _ = client.post(
        "/api/auth/login", json_body={"email": DEMO_EMAIL, "password": "***REDACTED-SECRET***"}
    )
    assert status == 401
    payload = json.loads(body)
    assert payload["message"] == "Email or password is incorrect."
    assert "field_errors" not in payload


def test_login_with_empty_fields_reports_field_errors(client):
    status, body, _ = client.post("/api/auth/login", json_body={"email": "", "password": ""})
    assert status == 400
    payload = json.loads(body)
    assert payload["field_errors"]["email"] == "Email is required."
    assert payload["field_errors"]["password"] == "Password is required."


def test_api_route_without_session_returns_401_json(client):
    status, body, _ = client.get("/api/topics")
    assert status == 401
    payload = json.loads(body)
    assert payload["error"] == "authentication_required"


def test_html_route_without_session_redirects_to_login(client):
    status, _, headers = client.get("/topics")
    assert status == 302
    assert headers["Location"].startswith("/login?next=/topics")


def test_root_redirects_to_login_when_signed_out(client):
    status, _, headers = client.get("/")
    assert status == 302
    assert headers["Location"] == "/login"


def test_root_redirects_to_dashboard_when_signed_in(auth_client):
    status, _, headers = auth_client.get("/")
    assert status == 302
    assert headers["Location"] == "/dashboard"


def test_signed_in_page_renders_navigation_and_identity(auth_client):
    status, body, _ = auth_client.get("/dashboard")
    assert status == 200
    for needle in ("Kafkalens", "Dashboard", "Topics", "Groups", "Sign out", "Cenius Demo"):
        assert needle in body


def test_logout_invalidates_the_session(auth_client):
    status, _, _ = auth_client.post("/api/auth/logout")
    assert status == 200
    status, _, headers = auth_client.get("/dashboard")
    assert status == 302
    assert headers["Location"].startswith("/login")


def test_form_login_path_works_without_javascript(client):
    status, _, headers = client.post(
        "/login",
        form={"email": DEMO_EMAIL, "password": DEMO_PASSWORD, "next": "/groups"},
    )
    assert status == 303
    assert headers["Location"] == "/groups"
    status, body, _ = client.get("/groups")
    assert status == 200
    assert "Consumer groups" in body


def test_cross_site_post_is_rejected(auth_client):
    status, _, _ = auth_client.post(
        "/api/topics",
        json_body={"name": "evil.topic", "partitions": 1, "replication_factor": 1},
        headers={"Origin": "http://attacker.example"},
    )
    assert status == 403


def test_security_headers_are_present(client):
    _, _, headers = client.get("/login")
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    csp = headers["Content-Security-Policy"]
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp


def test_static_assets_are_served_locally(client):
    status, body, headers = client.get("/static/css/app.css")
    assert status == 200
    assert headers["Content-Type"].startswith("text/css")
    assert "--accent: #0074ca" in body
    for path in (
        "/static/js/app.js",
        "/static/js/login.js",
        "/static/js/topics.js",
        "/static/js/messages.js",
        "/static/js/sparkline.js",
        "/static/js/topic_admin.js",
        "/static/favicon.svg",
        "/static/fonts/lexend-latin.woff2",
    ):
        status, _, _ = client.get(path)
        assert status == 200, path


def test_expired_session_redirect_preserves_target_and_explains(client):
    status, body, headers = client.get(
        "/topics", headers={"Cookie": "kafkalens_session=no-longer-valid"}
    )
    assert status == 302
    assert headers["Location"].endswith("&expired=1")
    assert "next=/topics" in headers["Location"]

    status, body, _ = client.get("/login?next=/topics&expired=1")
    assert status == 200
    assert "Your session expired" in body
    assert 'value="/topics"' in body
