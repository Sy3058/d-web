import pytest
from httpx import ASGITransport, AsyncClient

from src.main import app


@pytest.mark.parametrize(
    ("field_count", "field_size", "expected_status"),
    [
        pytest.param(1, 6, 401, id="small-form"),
        pytest.param(1000, 1, 401, id="max-fields"),
        pytest.param(1001, 1, 400, id="too-many-fields"),
        pytest.param(1, 1024 * 1024 - len(b"nickname"), 401, id="max-field-size"),
        pytest.param(1, 1024 * 1024 - len(b"nickname") + 1, 400, id="oversized-field"),
    ],
)
async def test_profile_urlencoded_form_limits_before_authentication(
    field_count, field_size, expected_status
):
    body = b"&".join([b"nickname=" + b"x" * field_size] * field_count)
    # No cookies: accepted forms stop at authentication without querying the database.
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test.example"
    ) as client:
        response = await client.put(
            "/auth/me/profile",
            content=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    assert response.status_code == expected_status, response.text
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("suffix", ["", "%0A"])
async def test_profile_route_rejects_trailing_newline(suffix):
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test.example"
    ) as client:
        response = await client.put(f"/auth/me/profile{suffix}", data={"nickname": "new"})

    assert response.status_code == (404 if suffix else 401)
    if not suffix:
        assert response.headers["cache-control"] == "no-store"
