import pytest
from fastapi import FastAPI, status
from httpx import ASGITransport, AsyncClient
from py_common.errors import JooyaException, setup_exception_handlers


@pytest.fixture
def app():
    app = FastAPI()
    setup_exception_handlers(app)

    @app.get("/test-error")
    async def trigger_error():
        raise JooyaException(
            status_code=status.HTTP_400_BAD_REQUEST,
            title="Invalid Operation",
            detail="The requested action is not permitted.",
        )

    @app.get("/test-unhandled")
    async def trigger_unhandled():
        raise RuntimeError("Something exploded")

    return app


@pytest.mark.asyncio
async def test_rfc9457_custom_error(app):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/test-error")
        assert response.status_code == 400
        assert response.headers["content-type"] == "application/problem+json"
        data = response.json()
        assert data["title"] == "Invalid Operation"
        assert data["detail"] == "The requested action is not permitted."
        assert data["status"] == 400
        assert "trace_id" in data


@pytest.mark.asyncio
async def test_rfc9457_unhandled_error(app):
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/test-unhandled")
        assert response.status_code == 500
        assert response.headers["content-type"] == "application/problem+json"
        data = response.json()
        assert data["title"] == "Internal Server Error"
        assert data["status"] == 500
