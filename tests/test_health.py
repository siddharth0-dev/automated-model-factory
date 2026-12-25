import httpx
import pytest

from amf.app import app


@pytest.mark.asyncio
async def test_liveness() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Correlation-ID"]


@pytest.mark.asyncio
async def test_correlation_id_is_preserved() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/health/live",
            headers={"X-Correlation-ID": "test-correlation"},
        )

    assert response.status_code == 200
    assert response.headers["X-Correlation-ID"] == "test-correlation"
