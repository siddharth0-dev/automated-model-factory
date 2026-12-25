import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from amf.app import app
from amf.auth import get_actor
from amf.config import Settings, get_settings


@pytest.mark.asyncio
async def test_security_headers() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health/live")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.asyncio
async def test_production_auth_rejects_missing_bearer(monkeypatch) -> None:
    monkeypatch.setenv("AMF_AUTH_MODE", "production")
    monkeypatch.setenv("AMF_API_BEARER_TOKEN", "test-production-token-123456")
    get_settings.cache_clear()
    try:
        with pytest.raises(HTTPException) as exc:
            await get_actor(authorization=None)

        assert exc.value.status_code == 401
    finally:
        get_settings.cache_clear()


def test_settings_keep_auth_defaults_explicit() -> None:
    settings = Settings()
    assert settings.auth_mode == "development"
