"""Malformed requests get a 4xx that says what's wrong, never a 500 and never the submitted values back."""
from fastapi.testclient import TestClient

from tests.test_api import app_env, register  # noqa: F401  (fixture)


def test_binary_body_where_json_is_expected_is_a_422_not_a_500(app_env):
    with TestClient(app_env, raise_server_exceptions=False) as c:
        register(c, app_env, "b@example.com")
        r = c.put("/api/account/avatar", content=b"\x89PNG\r\n\x1a\n\x00\xffbinary", headers={"content-type": "image/png"})
        assert r.status_code == 422
        assert r.json()["detail"] and all(set(e) == {"loc", "msg", "type"} for e in r.json()["detail"])


def test_broken_json_is_a_422(app_env):
    with TestClient(app_env, raise_server_exceptions=False) as c:
        register(c, app_env, "j@example.com")
        r = c.post("/api/search", content=b'{"origins": ["YWG"', headers={"content-type": "application/json"})
        assert r.status_code == 422


def test_rejected_values_are_not_echoed_back(app_env):
    with TestClient(app_env, raise_server_exceptions=False) as c:
        # A missing field: FastAPI's default handler would return the whole body, password included.
        r = c.post("/api/auth/login", json={"password": "hunter2-secret"})
        assert r.status_code == 422 and "hunter2-secret" not in r.text and "input" not in r.text
