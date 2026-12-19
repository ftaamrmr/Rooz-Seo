from fastapi.testclient import TestClient

from app.core.config import settings


def test_platform_admin_list_routes(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    base_url = f"{settings.API_V1_STR}/admin"
    users = client.get(
        f"{base_url}/users?skip=0&limit=1", headers=superuser_token_headers
    )
    assert users.status_code == 200
    assert users.json()["count"] >= 1
    assert len(users.json()["data"]) == 1

    for path in ("/stores", "/jobs", "/errors", "/audit-logs"):
        response = client.get(
            f"{base_url}{path}?skip=0&limit=1", headers=superuser_token_headers
        )
        assert response.status_code == 200
        assert isinstance(response.json(), list)
