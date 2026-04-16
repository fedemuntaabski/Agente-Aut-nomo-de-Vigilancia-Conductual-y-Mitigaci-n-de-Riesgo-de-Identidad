"""Pytest Configuration and Shared Fixtures"""
import pytest
from unittest.mock import MagicMock


@pytest.fixture
def mock_supabase():
    """Mock Supabase client for testing"""
    return MagicMock()


@pytest.fixture
def mock_redis():
    """Mock Redis client for testing"""
    return MagicMock()


@pytest.fixture
def sample_event():
    """Sample event for testing"""
    return {
        "user_id": "user_test_001",
        "ip_address": "192.168.1.100",
        "hostname": "WORKSTATION-01",
        "process_name": "powershell.exe",
        "event_type": "auth",
        "timestamp": "2024-01-15T10:30:00Z"
    }


@pytest.fixture
def sample_user():
    """Sample user for testing"""
    return {
        "id": 1,
        "username": "john_doe",
        "email": "john@example.com",
        "created_at": "2024-01-01T00:00:00Z"
    }
