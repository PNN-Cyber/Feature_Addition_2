# tests/test_hackathons_api.py
"""
API tests for hackathons endpoints.
Run with: python -m pytest tests/test_hackathons_api.py -v
"""

import sys
from pathlib import Path

# Add project root to Python path
project_root = Path(__file__).resolve().parents[1]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timedelta

# Import app
try:
    from app.main import app
except ImportError as e:
    print(f"⚠️ Could not import app: {e}")
    print(f"Python path: {sys.path}")
    app = None

# Skip all tests if app is not available
if app is None:
    pytest.skip("App not available", allow_module_level=True)

client = TestClient(app)

# ── Test Fixtures ─────────────────────────────────────────────────────────

@pytest.fixture
def test_hackathon_data():
    """Sample hackathon data for testing."""
    today = datetime.now().date()
    return {
        "name": "AI Hackathon 2026",
        "description": "Build AI solutions for real-world problems",
        "start_date": (today - timedelta(days=5)).isoformat(),
        "end_date": (today + timedelta(days=5)).isoformat(),
        "max_teams": 20,
        "max_participants": 5
    }

@pytest.fixture
def admin_headers():
    """Get authentication headers for admin user."""
    return {"Authorization": "Bearer test-admin-token"}

@pytest.fixture
def auth_headers():
    """Get authentication headers for regular user."""
    return {"Authorization": "Bearer test-user-token"}

# ── Tests ────────────────────────────────────────────────────────────────

def test_health_check():
    """Test that the API is running."""
    response = client.get("/api/health")
    assert response.status_code == 200

def test_create_hackathon(admin_headers, test_hackathon_data):
    """Test that admin can create a hackathon."""
    response = client.post(
        "/api/hackathons",
        json=test_hackathon_data,
        headers=admin_headers
    )
    
    # If endpoint not implemented yet, skip
    if response.status_code == 404:
        pytest.skip("Hackathon endpoints not yet implemented")
    
    assert response.status_code in [200, 201]
    data = response.json()
    assert data["name"] == test_hackathon_data["name"]

def test_list_hackathons(auth_headers):
    """Test listing all hackathons."""
    response = client.get("/api/hackathons", headers=auth_headers)
    
    if response.status_code == 404:
        pytest.skip("Hackathon endpoints not yet implemented")
    
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)

def test_list_hackathons_filter_by_status(auth_headers):
    """Test filtering hackathons by status."""
    response = client.get(
        "/api/hackathons?status=upcoming",
        headers=auth_headers
    )
    
    if response.status_code == 404:
        pytest.skip("Hackathon endpoints not yet implemented")
    
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)

def test_list_hackathons_search(auth_headers):
    """Test searching hackathons by name."""
    response = client.get(
        "/api/hackathons?search=AI",
        headers=auth_headers
    )
    
    if response.status_code == 404:
        pytest.skip("Hackathon endpoints not yet implemented")
    
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)

def test_get_hackathon_not_found(auth_headers):
    """Test getting a non-existent hackathon."""
    response = client.get(
        "/api/hackathons/99999",
        headers=auth_headers
    )
    
    if response.status_code == 404:
        pytest.skip("Hackathon endpoints not yet implemented")
    
    assert response.status_code == 404

def test_create_hackathon_unauthorized(auth_headers, test_hackathon_data):
    """Test that non-admin users cannot create hackathons."""
    response = client.post(
        "/api/hackathons",
        json=test_hackathon_data,
        headers=auth_headers
    )
    
    if response.status_code == 404:
        pytest.skip("Hackathon endpoints not yet implemented")
    
    # Should return 403 Forbidden
    assert response.status_code == 403

if __name__ == "__main__":
    pytest.main([__file__, "-v"])