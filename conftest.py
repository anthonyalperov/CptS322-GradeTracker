import sys
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parent / "code" / "backend")
)

import pytest
import database
from auth import hash_password, create_session


@pytest.fixture
def authenticate():
    def login(client, role, person_id=1):
        username = f"test_{role}_{person_id}"

        student_id = person_id if role == "student" else None
        instructor_id = person_id if role == "instructor" else None

        with database.get_connection() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO users
                (username, password_hash, role, student_id, instructor_id)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    username,
                    hash_password("TestPassword123!"),
                    role,
                    student_id,
                    instructor_id
                )
            )

            user = connection.execute(
                "SELECT id FROM users WHERE username = ?",
                (username,)
            ).fetchone()

        token = create_session(user["id"])
        client.cookies.clear()
        client.cookies.set("session_token", token)

        return client

    return login
