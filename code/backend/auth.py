import hashlib
import hmac
import secrets
import time

from database import get_connection

SESSION_DURATION = 86400
HASH_ITERATIONS = 600000


def hash_password(password):
    salt = secrets.token_hex(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        bytes.fromhex(salt),
        HASH_ITERATIONS
    ).hex()

    return f"{salt}:{password_hash}"


def verify_password(password, stored_hash):
    salt, expected_hash = stored_hash.split(":", 1)

    actual_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        bytes.fromhex(salt),
        HASH_ITERATIONS
    ).hex()

    return hmac.compare_digest(
        actual_hash, expected_hash
    )


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(user_id):
    token = secrets.token_urlsafe(32)
    expires_at = int(time.time()) + SESSION_DURATION

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO sessions
            (token_hash, user_id, expires_at)
            VALUES (?, ?, ?)
            """,
            (hash_token(token), user_id, expires_at)
        )

    return token


def get_session_user(token):
    with get_connection() as connection:
        return connection.execute(
            """
            SELECT users.id, users.username,
                   users.role, users.student_id,
                   users.instructor_id
            FROM sessions
            JOIN users ON sessions.user_id = users.id
            WHERE sessions.token_hash = ?
            AND sessions.expires_at > ?
            """,
            (hash_token(token), int(time.time()))
        ).fetchone()


def delete_session(token):
    with get_connection() as connection:
        connection.execute(
            "DELETE FROM sessions WHERE token_hash = ?",
            (hash_token(token),)
        )