"""Integration tests: require PostgreSQL (DATABASE_URL). Run: pytest tests/ -v

Uses one async client scope to avoid asyncpg/SQLAlchemy event-loop conflicts across tests.
"""
import random

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_api_integration_flow():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/api/health")
        assert r.status_code == 200
        assert r.json().get("status") == "healthy"

        email = f"pytest_{random.randint(1, 10_000_000)}@example.com"
        r = await client.post(
            "/api/auth/register",
            json={"email": email, "password": "pytest-secret-12", "full_name": "Py Test"},
        )
        assert r.status_code == 200, r.text
        reg = r.json()
        assert "tokens" in reg and reg["tokens"].get("access_token")
        tok = reg["tokens"]["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}

        r = await client.get("/api/dashboard/stats", headers=headers)
        assert r.status_code == 200, r.text
        assert "total_leads" in r.json()

        r = await client.post(
            "/api/campaigns",
            headers=headers,
            json={
                "name": "Pytest campaign",
                "icp_description": "B2B SaaS companies 10-200 employees in North America.",
                "settings": {"max_leads": 2},
            },
        )
        assert r.status_code == 200, r.text
        cid = r.json()["id"]

        r = await client.get("/api/campaigns", headers=headers)
        assert r.status_code == 200
        assert any(str(c["id"]) == str(cid) for c in r.json())

        r = await client.get(f"/api/campaigns/{cid}", headers=headers)
        assert r.status_code == 200

        r = await client.get("/api/leads", headers=headers)
        assert r.status_code == 200

        r = await client.get("/api/messages", headers=headers)
        assert r.status_code == 200

        r = await client.get("/api/dashboard/activity", headers=headers)
        assert r.status_code == 200

        r = await client.get("/api/analytics/overview", headers=headers)
        assert r.status_code == 200

        r = await client.get("/api/settings/gmail/status", headers=headers)
        assert r.status_code == 200

        r = await client.get("/api/leads?status=not_a_real_status", headers=headers)
        assert r.status_code == 400

        r = await client.post(
            "/api/auth/register",
            json={"email": email, "password": "other-pass-12", "full_name": "Other"},
        )
        assert r.status_code == 400
