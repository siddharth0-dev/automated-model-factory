import httpx
import pytest

from amf.app import app


@pytest.mark.asyncio
async def test_openapi_contract_is_available() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/openapi.json")

    assert response.status_code == 200
    document = response.json()
    assert document["info"]["title"] == "Automated Model Factory"
    assert "/health/live" in document["paths"]
    assert "/health/ready" in document["paths"]
    assert "get" in document["paths"]["/v1/organizations"]
    assert "get" in document["paths"]["/v1/organizations/{organization_id}/projects"]
    assert "get" in document["paths"]["/v1/projects/{project_id}/datasets"]
    assert "get" in document["paths"]["/v1/projects/{project_id}/pipelines"]
    assert "get" in document["paths"]["/v1/projects/{project_id}/runs"]
    assert "get" in document["paths"]["/v1/projects/{project_id}/artifacts"]
    assert "get" in document["paths"]["/v1/projects/{project_id}/policies"]


@pytest.mark.asyncio
async def test_docs_and_assets_are_local_and_allowed_by_csp() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        docs = await client.get("/docs")
        bundle = await client.get("/docs-assets/swagger-ui-bundle.js")

    assert docs.status_code == 200
    assert "https://cdn.jsdelivr.net" not in docs.text
    assert "/docs-assets/swagger-ui-bundle.js" in docs.text
    assert "'unsafe-inline'" in docs.headers["content-security-policy"]
    assert bundle.status_code == 200
    assert "javascript" in bundle.headers["content-type"]
