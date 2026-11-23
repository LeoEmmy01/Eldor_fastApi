import asyncio
import io
import uuid

from PIL import Image

from app.models.user import User
from app.storage.local_storage import LocalStorage


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), (30, 80, 120)).save(buffer, format="PNG")
    return buffer.getvalue()


def _login(client, email: str, password: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_registration_accepts_username_and_profile_returns_it(client):
    email = f"profile-{uuid.uuid4().hex[:8]}@example.com"
    password = "Secret123!"
    registered = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "username": "Emmy"},
    )
    assert registered.status_code == 200, registered.text
    assert registered.json()["username"] == "Emmy"
    assert registered.json()["profile_picture_url"] is None

    profile = client.get(
        "/api/v1/auth/me",
        headers=_login(client, email, password),
    )
    assert profile.status_code == 200, profile.text
    assert profile.json()["username"] == "Emmy"
    assert profile.json()["email"] == email


def test_registration_can_upload_and_serve_profile_picture(client, db):
    email = f"avatar-{uuid.uuid4().hex[:8]}@example.com"
    password = "Secret123!"
    registered = client.post(
        "/api/v1/auth/register-with-profile",
        data={"email": email, "password": password, "username": "Room Designer"},
        files={"profile_picture": ("avatar.png", _png_bytes(), "image/png")},
    )
    assert registered.status_code == 200, registered.text
    body = registered.json()
    assert body["username"] == "Room Designer"
    assert body["profile_picture_url"].endswith("?kind=profiles")

    headers = _login(client, email, password)
    profile = client.get("/api/v1/auth/me", headers=headers)
    assert profile.status_code == 200, profile.text
    assert profile.json()["profile_picture_url"] == body["profile_picture_url"]

    image = client.get(body["profile_picture_url"], headers=headers)
    assert image.status_code == 200, image.text
    assert image.headers["content-type"] == "image/png"

    user = db.query(User).filter(User.email == email).first()
    filename = body["profile_picture_url"].split("/files/", 1)[1].split("?", 1)[0]
    asyncio.run(
        LocalStorage().delete_file(f"profiles/{user.id}/{filename}")
    )
