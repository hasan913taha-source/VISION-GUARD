"""SQLite connection and schema lifecycle for VisionGuard."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from config import settings


def connect() -> sqlite3.Connection:
    path = Path(settings.DATABASE_PATH)
    if str(settings.DATABASE_PATH) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    return conn


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE,
 password_hash TEXT NOT NULL, role TEXT NOT NULL, is_active INTEGER NOT NULL,
 created_on TEXT NOT NULL, last_login_on TEXT
);
CREATE TABLE IF NOT EXISTS employees (
 id INTEGER PRIMARY KEY AUTOINCREMENT, employee_id TEXT NOT NULL UNIQUE,
 name TEXT NOT NULL, department TEXT, face_embedding BLOB, image_path TEXT,
 added_on TEXT NOT NULL, is_active INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS cameras (
 id INTEGER PRIMARY KEY AUTOINCREMENT, camera_id TEXT NOT NULL UNIQUE,
 rtsp_url TEXT NOT NULL, location TEXT, stream_host TEXT, stream_port INTEGER,
 stream_path TEXT, credential_ref TEXT, status TEXT NOT NULL,
 last_heartbeat TEXT, last_error TEXT, created_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY AUTOINCREMENT, camera_id TEXT NOT NULL,
 event_type TEXT NOT NULL, timestamp TEXT NOT NULL,
 camera_id_fk INTEGER REFERENCES cameras(id) ON DELETE SET NULL,
 person_id INTEGER REFERENCES employees(id) ON DELETE SET NULL,
 confidence REAL, snapshot_face_path TEXT, snapshot_frame_path TEXT,
 status TEXT NOT NULL, notes TEXT
);
CREATE TABLE IF NOT EXISTS alerts (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 event_id INTEGER NOT NULL,
 alert_time TEXT NOT NULL, channel TEXT NOT NULL, email_sent INTEGER NOT NULL,
 email_status TEXT, recipients TEXT, attempt_count INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS employee_schedules (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 employee_id_fk INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
 zone_camera_ids TEXT NOT NULL, shift_start TEXT NOT NULL, shift_end TEXT NOT NULL,
 weekdays TEXT NOT NULL, lunch_start TEXT, lunch_end TEXT,
 grace_minutes INTEGER NOT NULL, is_active INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_logs (
 id INTEGER PRIMARY KEY AUTOINCREMENT, action TEXT NOT NULL, actor_user_id INTEGER,
 target TEXT, detail TEXT, created_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS system_logs (
 id INTEGER PRIMARY KEY AUTOINCREMENT, message TEXT NOT NULL, log_time TEXT NOT NULL,
 log_level TEXT NOT NULL, source TEXT
);
CREATE INDEX IF NOT EXISTS ix_employee_schedules_employee_active ON employee_schedules(employee_id_fk,is_active);
CREATE INDEX IF NOT EXISTS ix_audit_logs_time_actor ON audit_logs(created_on,actor_user_id);
CREATE INDEX IF NOT EXISTS ix_system_logs_time_level ON system_logs(log_time,log_level);
CREATE INDEX IF NOT EXISTS ix_alerts_event_channel ON alerts(event_id,channel);
CREATE INDEX IF NOT EXISTS ix_events_timestamp_camera ON events(timestamp,camera_id_fk);
CREATE INDEX IF NOT EXISTS ix_events_person_type_time ON events(person_id,event_type,timestamp);
CREATE INDEX IF NOT EXISTS ix_events_camera_id ON events(camera_id);
CREATE INDEX IF NOT EXISTS ix_events_event_type ON events(event_type);
CREATE INDEX IF NOT EXISTS ix_events_status ON events(status);
"""


def init_db() -> None:
    with connect() as db:
        db.executescript(SCHEMA)


init_db()


def get_db() -> Generator[sqlite3.Connection, None, None]:
    db = connect()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


@contextmanager
def session_scope() -> Generator[sqlite3.Connection, None, None]:
    db = connect()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
