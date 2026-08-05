import uuid

import pytest

from app.application.auth_service import AuthService
from app.infrastructure.security import (
    create_password_reset_token,
    create_refresh_token,
    hash_password,
    verify_password,
)


class FakeUser:
    def __init__(self, password: str = "OriginalPass1", is_active: bool = True):
        self.id = uuid.uuid4()
        self.email = "user@example.com"
        self.hashed_password = hash_password(password)
        self.is_active = is_active


class FakeResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class FakeSession:
    """Minimal stand-in for AsyncSession covering the reads these paths make."""

    def __init__(self, user=None):
        self.user = user
        self.flushed = False

    async def execute(self, _stmt):
        return FakeResult(self.user)

    async def flush(self):
        self.flushed = True


@pytest.mark.asyncio
async def test_reset_password_replaces_hash():
    user = FakeUser("OriginalPass1")
    service = AuthService(FakeSession(user))
    token = create_password_reset_token(user.id, user.hashed_password)

    await service.reset_password(token, "BrandNewPass1")

    assert verify_password("BrandNewPass1", user.hashed_password)
    assert not verify_password("OriginalPass1", user.hashed_password)


@pytest.mark.asyncio
async def test_reset_token_is_single_use():
    user = FakeUser("OriginalPass1")
    service = AuthService(FakeSession(user))
    token = create_password_reset_token(user.id, user.hashed_password)

    await service.reset_password(token, "BrandNewPass1")

    with pytest.raises(ValueError, match="already been used"):
        await service.reset_password(token, "ThirdPassword1")


@pytest.mark.asyncio
async def test_reset_rejects_non_reset_token():
    user = FakeUser()
    service = AuthService(FakeSession(user))
    refresh = create_refresh_token(user.id)

    with pytest.raises(ValueError, match="Invalid or expired reset link"):
        await service.reset_password(refresh, "BrandNewPass1")


@pytest.mark.asyncio
async def test_reset_rejects_garbage_token():
    service = AuthService(FakeSession(FakeUser()))

    with pytest.raises(ValueError, match="Invalid or expired reset link"):
        await service.reset_password("not-a-jwt", "BrandNewPass1")


@pytest.mark.asyncio
async def test_request_password_reset_returns_none_for_unknown_email():
    service = AuthService(FakeSession(None))

    assert await service.request_password_reset("nobody@example.com") is None


@pytest.mark.asyncio
async def test_request_password_reset_returns_none_for_inactive_user():
    service = AuthService(FakeSession(FakeUser(is_active=False)))

    assert await service.request_password_reset("user@example.com") is None


@pytest.mark.asyncio
async def test_change_password_requires_current_password():
    user = FakeUser("OriginalPass1")
    service = AuthService(FakeSession(user))

    with pytest.raises(ValueError, match="Current password is incorrect"):
        await service.change_password(user, "WrongPass1", "BrandNewPass1")

    assert verify_password("OriginalPass1", user.hashed_password)


@pytest.mark.asyncio
async def test_change_password_succeeds():
    user = FakeUser("OriginalPass1")
    service = AuthService(FakeSession(user))

    await service.change_password(user, "OriginalPass1", "BrandNewPass1")

    assert verify_password("BrandNewPass1", user.hashed_password)


@pytest.mark.asyncio
async def test_authenticate_normalizes_email():
    user = FakeUser("OriginalPass1")
    session = FakeSession(user)
    service = AuthService(session)

    result = await service.authenticate("  User@Example.COM  ", "OriginalPass1")

    assert result is user


@pytest.mark.asyncio
async def test_authenticate_rejects_inactive_user():
    user = FakeUser("OriginalPass1", is_active=False)
    service = AuthService(FakeSession(user))

    with pytest.raises(ValueError, match="Account is disabled"):
        await service.authenticate("user@example.com", "OriginalPass1")


@pytest.mark.asyncio
async def test_refresh_rejects_access_token_type():
    from app.infrastructure.security import create_access_token

    user = FakeUser()
    service = AuthService(FakeSession(user))
    access = create_access_token(user.id)

    with pytest.raises(ValueError, match="Invalid or expired refresh token"):
        await service.refresh(access)


@pytest.mark.asyncio
async def test_refresh_accepts_refresh_token():
    user = FakeUser()
    service = AuthService(FakeSession(user))

    assert await service.refresh(create_refresh_token(user.id)) is user
