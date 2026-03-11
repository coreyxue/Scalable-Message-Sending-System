"""
Tests for mock SSO endpoints:
  GET  /sso/users   — list all users (login picker)
  POST /sso/login   — exchange user_id for JWT
"""
from services.api.tests.conftest import ALICE_ID, BOB_ID


async def test_list_users_returns_seeded_users(client):
    r = await client.get("/sso/users")

    assert r.status_code == 200
    ids = [u["id"] for u in r.json()]
    assert ALICE_ID in ids
    assert BOB_ID in ids


async def test_list_users_returns_expected_fields(client):
    r = await client.get("/sso/users")

    user = next(u for u in r.json() if u["id"] == ALICE_ID)
    assert user["username"] == "alice"
    assert user["email"] == "alice@example.com"


async def test_login_returns_token_and_profile(client):
    r = await client.post("/sso/login", json={"user_id": ALICE_ID})

    assert r.status_code == 200
    body = r.json()
    assert "token" in body
    assert body["user_id"] == ALICE_ID
    assert body["username"] == "alice"


async def test_login_token_is_a_jwt_string(client):
    r = await client.post("/sso/login", json={"user_id": BOB_ID})

    token = r.json()["token"]
    # A JWT has exactly three dot-separated segments
    assert token.count(".") == 2


async def test_login_unknown_user_returns_404(client):
    r = await client.post("/sso/login", json={"user_id": "00000000-0000-0000-0000-000000000000"})

    assert r.status_code == 404


async def test_login_missing_body_returns_422(client):
    r = await client.post("/sso/login", json={})

    assert r.status_code == 422
