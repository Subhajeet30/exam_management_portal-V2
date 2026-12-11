import sqlite3
from pathlib import Path
from werkzeug.security import generate_password_hash
from backend.config import DATABASE_PATH, ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_NAME

SCHEMA = r"""
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('admin','examiner','student')),
 phone TEXT DEFAULT '', department TEXT DEFAULT '', student_number TEXT DEFAULT '',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS courses (
 id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 description TEXT DEFAULT '', status TEXT NOT NULL DEFAULT 'Active', created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS examinations (
 id INTEGER PRIMARY KEY AUTOINCREMENT, course_id INTEGER NOT NULL REFERENCES courses(id),
 name TEXT NOT NULL, exam_type TEXT NOT NULL, duration_minutes INTEGER NOT NULL,
 max_marks REAL NOT NULL, instructions TEXT DEFAULT '',
 slot_creation_start TEXT NOT NULL, slot_creation_end TEXT NOT NULL,
 booking_start TEXT NOT NULL, booking_end TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'Draft', created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS examiner_assignments (
 id INTEGER PRIMARY KEY AUTOINCREMENT, examination_id INTEGER NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
 examiner_id INTEGER NOT NULL REFERENCES users(id), UNIQUE(examination_id, examiner_id)
);
CREATE TABLE IF NOT EXISTS rubrics (
 id INTEGER PRIMARY KEY AUTOINCREMENT, examination_id INTEGER NOT NULL REFERENCES examinations(id) ON DELETE CASCADE,
 criterion_name TEXT NOT NULL, max_marks REAL NOT NULL, weightage REAL NOT NULL DEFAULT 1,
 description TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS slots (
 id INTEGER PRIMARY KEY AUTOINCREMENT, examination_id INTEGER NOT NULL REFERENCES examinations(id),
 examiner_id INTEGER NOT NULL REFERENCES users(id), exam_date TEXT NOT NULL,
 start_time TEXT NOT NULL, end_time TEXT NOT NULL, capacity INTEGER NOT NULL CHECK(capacity > 0),
 available_seats INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Available', meeting_link TEXT DEFAULT '',
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(examiner_id, exam_date, start_time, end_time)
);
CREATE TABLE IF NOT EXISTS bookings (
 id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES users(id),
 slot_id INTEGER NOT NULL REFERENCES slots(id), booking_date TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 status TEXT NOT NULL DEFAULT 'Booked', UNIQUE(student_id, slot_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_booking_per_exam ON bookings(student_id, slot_id);
CREATE TABLE IF NOT EXISTS evaluations (
 id INTEGER PRIMARY KEY AUTOINCREMENT, booking_id INTEGER NOT NULL UNIQUE REFERENCES bookings(id),
 student_id INTEGER NOT NULL REFERENCES users(id), examiner_id INTEGER NOT NULL REFERENCES users(id),
 total_marks REAL NOT NULL, remarks TEXT DEFAULT '', evaluation_date TEXT DEFAULT CURRENT_TIMESTAMP,
 status TEXT NOT NULL DEFAULT 'Submitted'
);
CREATE TABLE IF NOT EXISTS evaluation_details (
 id INTEGER PRIMARY KEY AUTOINCREMENT, evaluation_id INTEGER NOT NULL REFERENCES evaluations(id) ON DELETE CASCADE,
 rubric_id INTEGER NOT NULL REFERENCES rubrics(id), marks_awarded REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
 id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id),
 title TEXT NOT NULL, message TEXT NOT NULL, is_read INTEGER NOT NULL DEFAULT 0,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_slots_exam_date ON slots(examination_id, exam_date);
CREATE INDEX IF NOT EXISTS idx_bookings_student ON bookings(student_id, status);
CREATE INDEX IF NOT EXISTS idx_exams_status ON examinations(status);
"""

def get_db():
    Path(DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

def init_db():
    db = get_db()
    try:
        db.executescript(SCHEMA)
        row = db.execute("SELECT id FROM users WHERE role='admin' LIMIT 1").fetchone()
        if not row:
            db.execute("INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,'admin')",
                       (ADMIN_NAME, ADMIN_EMAIL.lower(), generate_password_hash(ADMIN_PASSWORD)))
        db.commit()
    finally:
        db.close()
