
from database import get_connection, initialize_database
from auth import hash_password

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
        connection.commit()

    print("Sample GradeTracker data created successfully!")


if __name__ == "__main__":
    seed_database()
