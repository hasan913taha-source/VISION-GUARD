"""Isolated fixtures for the VisionGuard SQLite test suite."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

# --- Environment must be configured before the app package is imported ------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

_TMP_ROOT = Path(tempfile.mkdtemp(prefix="visionguard-tests-"))

os.environ.update(
    {
        "VG_ENV": "test",
        "VG_DEBUG": "false",
        "VG_DATABASE_PATH": str(_TMP_ROOT / "placeholder.db"),
        "VG_STORAGE_ROOT": str(_TMP_ROOT / "storage"),
        "VG_SNAPSHOT_FACE_DIR": str(_TMP_ROOT / "storage/faces"),
        "VG_SNAPSHOT_FRAME_DIR": str(_TMP_ROOT / "storage/frames"),
        "VG_REPORT_OUTPUT_DIR": str(_TMP_ROOT / "storage/reports"),
        "VG_EMPLOYEE_IMAGE_DIR": str(_TMP_ROOT / "storage/employees"),
        "VG_LOG_DIR": str(_TMP_ROOT / "storage/logs"),
        # Auth on, with a deterministic signing key.
        "VG_AUTH_REQUIRED": "true",
        "VG_SESSION_SECRET": "test-session-secret-value-of-sufficient-length",
        "VG_SESSION_TTL_MINUTES": "30",
        "VG_API_KEY": "",
        "VG_BOOTSTRAP_ADMIN_USERNAME": "",
        "VG_BOOTSTRAP_ADMIN_PASSWORD": "",
        # No outbound anything.
        "VG_EMAIL_ENABLED": "false",
        "VG_TWILIO_ENABLED": "false",
        "VG_LOG_TO_DB": "false",
        "VG_TIMEZONE": "Asia/Karachi",
        "VG_RTSP_CREDENTIALS": "{}",
        # Keep camera bootstrap from inventing rows during tests.
        "VG_DEFAULT_CAMERAS": "[]",
    }
)

from config import settings  # noqa: E402
from database import connect, init_db  # noqa: E402
import repositories as repo  # noqa: E402
from auth import hash_password  # noqa: E402
from models import Camera, CameraStatus, Employee, User, UserRole  # noqa: E402

TEST_PASSWORD = "correct-horse-battery"  # >= 12 chars, satisfies the policy


@pytest.fixture
def test_password() -> str:
    """Exposed as a fixture rather than imported: an unrelated `tests` package
    on sys.path would otherwise shadow `tests.conftest`."""
    return TEST_PASSWORD


@pytest.fixture
def db():
    """Use one isolated test database and clear it between tests."""
    init_db()
    handle = connect()
    try:
        yield handle
    finally:
        handle.close()
        with connect() as cleanup:
            for table in ("alerts", "events", "employee_schedules", "audit_logs", "system_logs", "users", "employees", "cameras"):
                cleanup.execute(f"DELETE FROM {table}")
            cleanup.execute("DELETE FROM sqlite_sequence")


@pytest.fixture
def admin_user(db):
    user = User(
        username="test-admin",
        password_hash=hash_password(TEST_PASSWORD),
        role=UserRole.ADMIN,
        is_active=True,
    )
    return repo.insert_user(db, user)


@pytest.fixture
def standard_user(db):
    user = User(
        username="test-viewer",
        password_hash=hash_password(TEST_PASSWORD),
        role=UserRole.STANDARD,
        is_active=True,
    )
    return repo.insert_user(db, user)


@pytest.fixture
def employee(db):
    emp = Employee(
        employee_id="EMP-001", name="Test Person", department="Security", is_active=True
    )
    return repo.insert_employee(db, emp)


@pytest.fixture
def cameras(db):
    rows = [
        Camera(
            camera_id="CAM-01", location="gate pillar", rtsp_url="rtsp://192.168.10.29:554/stream1",
            stream_host="192.168.10.29", stream_port=554, stream_path="/stream1",
            status=CameraStatus.OFFLINE,
        ),
        Camera(
            camera_id="CAM-02", location="roof top", rtsp_url="rtsp://192.168.10.56:554/stream1",
            stream_host="192.168.10.56", stream_port=554, stream_path="/stream1",
            status=CameraStatus.OFFLINE,
        ),
    ]
    return [repo.insert_camera(db, row) for row in rows]


@pytest.fixture
def api_settings():
    """Hand tests the live settings object and undo any mutation afterwards."""
    original = {
        key: getattr(settings, key)
        for key in (
            "AUTH_REQUIRED", "GEOFENCE_ENABLED", "EMAIL_ENABLED", "TWILIO_ENABLED",
            "ALERT_RETRY_ATTEMPTS", "ALERT_RETRY_BACKOFF_SECONDS", "LOGIN_MAX_ATTEMPTS",
            "FACE_MATCH_COSINE_THRESHOLD", "RTSP_CREDENTIALS", "SESSION_TTL_MINUTES",
            "GEOFENCE_ABSENCE_GRACE_MINUTES", "ENROLLMENT_MIN_EMBEDDINGS",
        )
    }
    yield settings
    for key, value in original.items():
        setattr(settings, key, value)
