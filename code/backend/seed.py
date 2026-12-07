
from database import get_connection, initialize_database
from auth import hash_password
import os

def seed_database():
    initialize_database()

    with get_connection() as connection:
        connection.execute(
            "INSERT OR IGNORE INTO instructors (id, name) VALUES (?, ?)",
            (1, "Professor Smith")
        )

        connection.execute(
            "INSERT OR IGNORE INTO students (id, name) VALUES (?, ?)",
            (1, "Student Alice")
        )

        connection.execute(
            "INSERT OR IGNORE INTO students (id, name) VALUES (?, ?)",
            (2, "Student Bob")
        )

        connection.execute(
            """
            INSERT OR IGNORE INTO courses (id, name, instructor_id)
            VALUES (?, ?, ?)
            """,
            (1, "CptS 322", 1)
        )

        connection.execute(
            """
            INSERT OR IGNORE INTO enrollments (student_id, course_id)
            VALUES (?, ?)
            """,
            (1, 1)
        )
        # Sprint 3 Issue #7: Demo login accounts
        demo_users = [
            ("alice", "AliceDemo123!", "student", 1, None),
            ("bob", "BobDemo123!", "student", 2, None),
            ("smith", "SmithDemo123!", "instructor", None, 1)
        ]

        for username, password, role, student_id, instructor_id in demo_users:
            connection.execute(
                """
                INSERT OR IGNORE INTO users
                (username, password_hash, role,
                 student_id, instructor_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    username,
                    hash_password(password),
                    role,
                    student_id,
                    instructor_id
                )
            )
        # Admin credentials must be supplied using environment variables.
        # No default admin password is committed to GitHub.
        admin_password = os.environ.get("GRADETRACKER_ADMIN_PASSWORD", "")
        admin_username = os.environ.get("GRADETRACKER_ADMIN_USERNAME", "admin")
        if admin_password:
            if len(admin_password) < 12:
                raise RuntimeError("GRADETRACKER_ADMIN_PASSWORD needs at least 12 characters")
            connection.execute("""INSERT OR IGNORE INTO users
                (username,password_hash,role,student_id,instructor_id)
                VALUES (?,?,'admin',NULL,NULL)""",
                (admin_username,hash_password(admin_password)))
        connection.commit()

    print("Sample GradeTracker data created successfully!")


if __name__ == "__main__":
    seed_database()
