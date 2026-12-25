import httpx
import pytest

from amf.app import create_app
from amf.config import Settings


@pytest.mark.asyncio
async def test_development_does_not_apply_request_rate_limit(monkeypatch) -> None:
    settings = Settings(environment="development", rate_limit_per_minute=1)
    monkeypatch.setattr("amf.app.get_settings", lambda: settings)
    app = create_app()
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        responses = [await client.get("/health/live") for _ in range(2)]

    assert [response.status_code for response in responses] == [200, 200]


@pytest.mark.asyncio
async def test_non_development_keeps_configured_request_rate_limit(monkeypatch) -> None:
    settings = Settings(environment="production", rate_limit_per_minute=1)
    monkeypatch.setattr("amf.app.get_settings", lambda: settings)
    app = create_app()
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        responses = [await client.get("/health/live") for _ in range(2)]

    assert responses[0].status_code == 200
    assert responses[1].status_code == 429
    assert responses[1].headers["Retry-After"] == "60"
