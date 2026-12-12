"""Server sessions replace a client-chosen user id (ADR 0024)."""

from __future__ import annotations

import pytest

from challengeforge.identity import ORGANIZER_ID, PARTICIPANT_ID
from challengeforge.identity.passwords import DEV_PASSWORD, SESSION_COOKIE


@pytest.mark.asyncio
async def test_header_alone_is_rejected(raw_client):
    response = await raw_client.get(
        "/api/v1/me", headers={"X-User-Id": str(PARTICIPANT_ID)}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


@pytest.mark.asyncio
async def test_login_sets_httponly_cookie_and_me(raw_client):
    response = await raw_client.post(
        "/api/v1/sessions",
        json={"user_id": str(PARTICIPANT_ID), "password": DEV_PASSWORD},
    )
    assert response.status_code == 200
    assert response.json()["role"] == "participant"
    set_cookie = response.headers["set-cookie"].lower()
    assert "httponly" in set_cookie
    assert SESSION_COOKIE in set_cookie
    me = await raw_client.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["id"] == str(PARTICIPANT_ID)


@pytest.mark.asyncio
async def test_wrong_password_does_not_sign_in(raw_client):
    response = await raw_client.post(
        "/api/v1/sessions",
        json={"user_id": str(ORGANIZER_ID), "password": "nope"},
    )
    assert response.status_code == 401
    me = await raw_client.get("/api/v1/me")
    assert me.status_code == 401


@pytest.mark.asyncio
async def test_logout_ends_the_session(raw_client):
    await raw_client.post(
        "/api/v1/sessions",
        json={"user_id": str(PARTICIPANT_ID), "password": DEV_PASSWORD},
    )
    gone = await raw_client.delete("/api/v1/sessions")
    assert gone.status_code == 204
    me = await raw_client.get("/api/v1/me")
    assert me.status_code == 401


@pytest.mark.asyncio
async def test_signed_in_user_is_not_replaced_by_a_header(raw_client):
    await raw_client.post(
        "/api/v1/sessions",
        json={"user_id": str(PARTICIPANT_ID), "password": DEV_PASSWORD},
    )
    me = await raw_client.get(
        "/api/v1/me", headers={"X-User-Id": str(ORGANIZER_ID)}
    )
    assert me.status_code == 200
    assert me.json()["id"] == str(PARTICIPANT_ID)
    assert me.json()["role"] == "participant"
