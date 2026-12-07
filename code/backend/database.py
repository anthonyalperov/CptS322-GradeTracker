import sqlite3
from pathlib import Path

DB_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "gradetracker.db"
)


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    with get_connection() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS instructors (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                instructor_id INTEGER NOT NULL,
                FOREIGN KEY (instructor_id)
                    REFERENCES instructors(id)
            );

            CREATE TABLE IF NOT EXISTS enrollments (
                student_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                PRIMARY KEY (student_id, course_id),
                FOREIGN KEY (student_id)
                    REFERENCES students(id),
                FOREIGN KEY (course_id)
                    REFERENCES courses(id)
            );

            CREATE TABLE IF NOT EXISTS grades (
                id INTEGER PRIMARY KEY,
                student_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                score REAL NOT NULL
                    CHECK (score >= 0 AND score <= 100),
                FOREIGN KEY (student_id, course_id)
                    REFERENCES enrollments(student_id, course_id)
            );

            
CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY,
    grade_id INTEGER NOT NULL,
    instructor_id INTEGER NOT NULL,
    comment TEXT NOT NULL CHECK (length(trim(comment)) > 0),
    FOREIGN KEY (grade_id)
        REFERENCES grades(id),
    FOREIGN KEY (instructor_id)
        REFERENCES instructors(id)
);


            -- Sprint 3 Issue #25: per-student per-course grade targets.
            CREATE TABLE IF NOT EXISTS academic_goals (
                student_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                target_percentage REAL NOT NULL
                    CHECK (target_percentage >= 0 AND target_percentage <= 100),
                PRIMARY KEY (student_id, course_id),
                FOREIGN KEY (student_id, course_id)
                    REFERENCES enrollments(student_id, course_id)
                    ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL
                    CHECK (role IN ('student', 'instructor', 'admin')),
                student_id INTEGER UNIQUE,
                instructor_id INTEGER UNIQUE,
                FOREIGN KEY (student_id)
                    REFERENCES students(id),
                FOREIGN KEY (instructor_id)
                    REFERENCES instructors(id),
                CHECK (
                    (role = 'student' AND student_id IS NOT NULL
                     AND instructor_id IS NULL)
                    OR
                    (role = 'instructor' AND instructor_id IS NOT NULL
                     AND student_id IS NULL)
                    OR
                    (role = 'admin' AND student_id IS NULL
                     AND instructor_id IS NULL)
                )
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                FOREIGN KEY (user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS grade_change_history (
                id INTEGER PRIMARY KEY,
                grade_id INTEGER NOT NULL,
                instructor_id INTEGER NOT NULL,
                old_score REAL NOT NULL,
                new_score REAL NOT NULL,
                changed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
                FOREIGN KEY (grade_id) REFERENCES grades(id),
                FOREIGN KEY (instructor_id) REFERENCES instructors(id)
            );

        """)
    migrate_admin_users()


def migrate_admin_users():
    """Upgrade pre-admin databases without losing users or sessions.

    SQLite cannot modify a CHECK constraint with ALTER TABLE. Rebuild only the
    users table; existing user IDs, sessions, courses, grades remain intact.
    """
    with sqlite3.connect(DB_PATH) as connection:
        existing = connection.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='users'"
        ).fetchone()
        if not existing or "'admin'" in existing[0]:
            return
        # Disable FK checks before BEGIN to permit replacing a referenced table.
        connection.execute("PRAGMA foreign_keys = OFF")
        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""CREATE TABLE users_admin_migration (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('student','instructor','admin')),
                student_id INTEGER UNIQUE,
                instructor_id INTEGER UNIQUE,
                FOREIGN KEY (student_id) REFERENCES students(id),
                FOREIGN KEY (instructor_id) REFERENCES instructors(id),
                CHECK ((role='student' AND student_id IS NOT NULL AND instructor_id IS NULL)
                    OR (role='instructor' AND instructor_id IS NOT NULL AND student_id IS NULL)
                    OR (role='admin' AND student_id IS NULL AND instructor_id IS NULL))
            )""")
            connection.execute("""INSERT INTO users_admin_migration
                (id,username,password_hash,role,student_id,instructor_id)
                SELECT id,username,password_hash,role,student_id,instructor_id FROM users""")
            connection.execute("DROP TABLE users")
            connection.execute("ALTER TABLE users_admin_migration RENAME TO users")
            connection.commit()
            connection.execute("PRAGMA foreign_keys = ON")
            problems = connection.execute("PRAGMA foreign_key_check").fetchall()
            if problems:
                raise RuntimeError(f"Database migration foreign-key errors: {problems}")
        except Exception:
            connection.rollback()
            raise
