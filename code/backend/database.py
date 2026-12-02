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
