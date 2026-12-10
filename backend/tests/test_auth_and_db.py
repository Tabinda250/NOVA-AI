from fastapi.testclient import TestClient


def register_user(client: TestClient, email: str, password: str = "StrongPass123!", name: str = "Test User") -> dict:
    res = client.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_register_login_refresh_and_logout(client: TestClient) -> None:
    auth_data = register_user(client, "alex@nova.ai", name="Alex Mercer")
    access = auth_data["access_token"]
    refresh = auth_data["refresh_token"]
    assert auth_data["user"]["email"] == "alex@nova.ai"

    # Duplicate email rejected
    dup = client.post(
        "/api/v1/auth/register",
        json={"name": "Alex 2", "email": "alex@nova.ai", "password": "StrongPass123!"},
    )
    assert dup.status_code == 409

    # Protected /auth/me requires valid bearer token
    unauthed = client.get("/api/v1/auth/me")
    assert unauthed.status_code == 401

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["name"] == "Alex Mercer"

    # Wrong password rejected
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alex@nova.ai", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login works
    good_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alex@nova.ai", "password": "StrongPass123!"},
    )
    assert good_login.status_code == 200

    # Refresh rotates token
    refreshed = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert refreshed.status_code == 200
    new_refresh = refreshed.json()["refresh_token"]
    assert new_refresh != refresh

    # Old refresh token cannot be reused
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert reused.status_code == 401

    # Logout revokes current refresh token
    logged_out = client.post("/api/v1/auth/logout", json={"refresh_token": new_refresh})
    assert logged_out.status_code == 204
    after_logout = client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert after_logout.status_code == 401


def test_preferences_and_user_isolated_conversations(client: TestClient) -> None:
    user_a = register_user(client, "usera@nova.ai", name="User A")
    user_b = register_user(client, "userb@nova.ai", name="User B")

    headers_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    # Preferences read & update
    prefs = client.get("/api/v1/preferences", headers=headers_a)
    assert prefs.status_code == 200
    assert prefs.json()["theme"] == "dark"

    updated_prefs = client.patch(
        "/api/v1/preferences",
        headers=headers_a,
        json={"theme": "light", "temperature": 0.4, "system_instructions": "Be concise."},
    )
    assert updated_prefs.status_code == 200
    assert updated_prefs.json()["theme"] == "light"
    assert updated_prefs.json()["temperature"] == 0.4

    # User A creates a conversation
    created = client.post(
        "/api/v1/conversations",
        headers=headers_a,
        json={"title": "Architecture Notes"},
    )
    assert created.status_code == 201
    conv_id = created.json()["id"]

    # User B cannot access, update, or delete User A's conversation
    assert client.get(f"/api/v1/conversations/{conv_id}", headers=headers_b).status_code == 404
    assert (
        client.patch(
            f"/api/v1/conversations/{conv_id}",
            headers=headers_b,
            json={"title": "Hijacked"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/conversations/{conv_id}", headers=headers_b).status_code == 404

    # User A can rename, pin, search, and delete
    renamed = client.patch(
        f"/api/v1/conversations/{conv_id}",
        headers=headers_a,
        json={"title": "NOVA System Design", "is_pinned": True},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "NOVA System Design"
    assert renamed.json()["is_pinned"] is True

    searched = client.get("/api/v1/conversations?q=System", headers=headers_a)
    assert searched.status_code == 200
    assert len(searched.json()) == 1

    deleted = client.delete(f"/api/v1/conversations/{conv_id}", headers=headers_a)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/conversations/{conv_id}", headers=headers_a).status_code == 404


def test_models_endpoint(client: TestClient) -> None:
    res = client.get("/api/v1/models")
    assert res.status_code == 200
    payload = res.json()
    assert payload["default_model"] in {"openai/gpt-oss-120b", "gpt-4o-mini"}
    assert len(payload["models"]) >= 1
