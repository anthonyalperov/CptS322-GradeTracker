import pytest
from fastapi.testclient import TestClient

import database
from auth import hash_password
from main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(
        database, "DB_PATH", tmp_path / "auth_test.db"
    )

    database.initialize_database()

    password = hash_password("TestPassword123!")

    with database.get_connection() as connection:
        connection.execute(
            "INSERT INTO students VALUES (1, 'Alice')"
        )
        connection.execute(
            "INSERT INTO students VALUES (2, 'Bob')"
        )
        connection.execute(
            "INSERT INTO instructors VALUES (1, 'Smith')"
        )
        connection.execute(
            """
            INSERT INTO users
            (username, password_hash, role, student_id)
            VALUES (?, ?, 'student', 1)
            """,
            ("alice", password)
        )
        connection.execute(
            """
            INSERT INTO users
            (username, password_hash, role, instructor_id)
            VALUES (?, ?, 'instructor', 1)
            """,
            ("smith", password)
        )

    with TestClient(app) as test_client:
        yield test_client


def login(client, username="alice"):
    return client.post("/login", json={
        "username": username,
        "password": "TestPassword123!"
    })


def test_successful_login(client):
    response = login(client)
    assert response.status_code == 200
    assert response.json()["role"] == "student"
    assert "session_token" in client.cookies


def test_incorrect_password(client):
    response = client.post("/login", json={
        "username": "alice",
        "password": "wrong"
    })
    assert response.status_code == 401


def test_unauthenticated_access(client):
    assert client.get("/me").status_code == 401


def test_current_user(client):
    assert login(client).status_code == 200
    response = client.get("/me")
    assert response.status_code == 200
    assert response.json()["username"] == "alice"


def test_logout_invalidates_session(client):
    assert login(client).status_code == 200
    token = client.cookies.get("session_token")
    assert client.post("/logout").status_code == 200
    assert client.get("/me").status_code == 401

    client.cookies.set("session_token", token)
    assert client.get("/me").status_code == 401


def test_student_can_access_own_grades(client):
    assert login(client).status_code == 200
    assert client.get("/students/1/grades").status_code == 200


def test_student_cannot_access_other_grades(client):
    assert login(client).status_code == 200
    assert client.get("/students/2/grades").status_code == 403


def test_student_cannot_modify_grades(client):
    assert login(client).status_code == 200
    response = client.post("/grades", json={
        "instructor_id": 1,
        "student_id": 1,
        "course_id": 1,
        "score": 95
    })
    assert response.status_code == 403


def test_student_dashboard_permissions(client):
    assert login(client).status_code == 200
    assert client.get("/student").status_code == 200
    assert client.get("/dashboard").status_code == 403


def test_instructor_dashboard_permissions(client):
    assert login(client, "smith").status_code == 200
    assert client.get("/dashboard").status_code == 200
    assert client.get("/student").status_code == 403


def test_logged_out_dashboard_redirects(client):
    for path in (
        "/student",
        "/dashboard",
        "/static/student.html",
        "/static/index.html"
    ):
        response = client.get(path, follow_redirects=True)
        assert response.url.path == "/static/login.html"
        assert response.status_code == 200
